"""Uma execução pedida pela app: agente, aprovações, progresso, resultado e registo.

The session is the same for every agent. It receives the agent's events
(AgentEvents), turns them into the progress the app polls, owns the human
approvals and accepts as cart changes only what was approved and observed.
"""

import asyncio
import secrets
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from agents.base import AgentError
from agents.registry import CODEX, ModelOption, build_agent
from agents.results import ObservedLinks, result_lists
from agents.settings import Settings
from approvals import ApprovalBroker
from sessions.activity import approval_text, describe
from sessions.models import Activity, Operation, Progress, SessionReport
from sessions.redaction import error_signal
from sessions.session_log import SessionLog


LOG_ROOT = Path(__file__).resolve().parents[1] / "logs"
APPROVAL_LABELS = {"approved": "aprovada; execução ainda por verificar", "rejected": "rejeitada",
                   "expired": "expirou", "cancelled": "cancelada"}
# Violations that make the result untrustworthy: stop the task.
FATAL_VIOLATIONS = {"unexpected_tool"}
VIOLATION_TEXTS = {"checkout_blocked": "Guardrail: tentativa de checkout bloqueada",
                   "unapproved_cart_action": "Guardrail: alteração ao carrinho sem aprovação bloqueada",
                   "unsupported_approval": "Erro: pedido de permissão nativo do Codex recusado",
                   "unexpected_tool": "Erro: ferramenta fora do servidor Call2Cart"}


class Job:
    def __init__(self, text: str, model: ModelOption = CODEX):
        self.id = uuid4().hex
        self.model = model
        self.report = SessionReport(text, model.id)
        self.status = "running"
        self.operations: dict[str, Operation] = {}
        self.result = None
        self.error_code = None
        self.links = ObservedLinks()
        self.readings: dict[str, str] = {}  # Page texts after cart actions are checked, not trusted.
        self.approval_windows = {}
        self.cart_changes = []
        self.cancel = asyncio.Event()
        self.task = None
        self.agent = None
        self.internal_url = None
        self.approval_secret = secrets.token_urlsafe(32)
        self.approvals = ApprovalBroker(self.approval_changed)
        self.metrics = {"mcp_calls": 0, "mcp_completed": 0, "mcp_failed": 0, "mcp_duration_ms": 0, "tools": [],
                        "violations": []}
        self.log = None
        self.logged_approvals = {}
        self.tool_arguments = {}

    def start_logging(self):
        if self.log is None:
            self.log = SessionLog(LOG_ROOT, self.id, self.report.request, self.report.started_at,
                                  model=self.model.id, secrets=(self.approval_secret,))

    def progress(self) -> Progress:
        return Progress(id=self.id, model=self.model.id, status=self.status, operations=list(self.operations.values()),
                        session=self.result, run_id=f"{self.model.kind}-{self.id}", error_code=self.error_code,
                        pending_approval=self.approvals.pending, approvals=self.approvals.history)

    # --- Approvals -----------------------------------------------------------------

    def approval_changed(self):
        current = self.approvals.current
        if current and current.id not in self.approval_windows:
            now = self.report.elapsed_ms()
            for window in self.approval_windows.values():
                if "approved" in window:
                    window.setdefault("end", now)
            self.approval_windows[current.id] = {"requested": now}
        elif current is None and self.approvals.history:
            last = self.approvals.history[-1]
            if last.status == "approved":
                self.approval_windows.setdefault(last.id, {}).setdefault("approved", self.report.elapsed_ms())
        if self.status in {"running", "waiting_approval"}:
            self.status = "waiting_approval" if self.approvals.current else "running"
        for entry in self.approvals.history:
            if self.logged_approvals.get(entry.id) != entry.status:
                self.logged_approvals[entry.id] = entry.status
                self.log_approval(entry)

    def log_approval(self, entry):
        if not self.log:
            return
        proposal = entry.proposal.model_dump(mode="json")
        if entry.status == "pending":
            self.log.step(f"Aprovação pedida: {approval_text(proposal)}")
            self.log.event("approval", approval_id=entry.id, status="pending", proposal=proposal)
            return
        elapsed = self.report.elapsed_ms() - self.approval_windows.get(entry.id, {}).get("requested", self.report.elapsed_ms())
        self.log.step(f"Aprovação {APPROVAL_LABELS[entry.status]} ({round(elapsed / 1000)} s)")
        self.log.event("approval", approval_id=entry.id, status=entry.status, wait_ms=elapsed)

    # --- AgentEvents -----------------------------------------------------------------

    def stage(self, text: str):
        if self.log:
            self.log.event("stage", text=text)

    def ready(self, text: str):
        self.operations["ready"] = Operation(id="ready", elapsed_ms=self.report.elapsed_ms(), description=text, status="completed")

    def message(self, role: str, **content):
        if self.log:
            self.log.message(role, **content)

    def usage(self, tokens: dict):
        self.metrics["tokens"] = tokens

    def violation(self, code: str):
        self.metrics["violations"].append(code)
        if self.log:
            self.log.step(VIOLATION_TEXTS.get(code, f"Guardrail: {code}"))
        if code in FATAL_VIOLATIONS or code == "unsupported_approval":
            self.error_code = code
        if code in FATAL_VIOLATIONS:
            self.cancel.set()

    def operation(self, call_id: str, tool: str, arguments) -> Operation:
        operation = self.operations.get(call_id)
        if operation is None:
            operation = Operation(id=call_id, elapsed_ms=self.report.elapsed_ms(), description=describe(tool, arguments),
                                  tool=tool, status="running")
            self.operations[call_id] = operation
            self.metrics["mcp_calls"] += 1
            self.metrics.setdefault("first_tool_ms", operation.elapsed_ms)
        return operation

    def tool_started(self, call_id: str, tool: str, arguments):
        self.tool_arguments[call_id] = arguments
        operation = self.operation(call_id, tool, arguments)
        if self.log:
            self.log.step(operation.description)

    def tool_finished(self, call_id: str, tool: str, *, ok: bool, duration_ms, result, error):
        operation = self.operation(call_id, tool, None)
        description = operation.description
        if self.log:
            if not ok:
                self.log.step(f"Falhou: {description} ({error_signal(error)})")
            self.log.tool(call_id, tool, self.tool_arguments.get(call_id), status="ok" if ok else "error", duration_ms=duration_ms, result=result, error=error)
        operation.status = "completed" if ok else "error"
        operation.description = description if ok else f"Falhou: {description}"
        operation.duration_ms = duration_ms
        self.metrics["mcp_completed"] += 1
        self.metrics["mcp_failed"] += int(not ok)
        self.metrics["mcp_duration_ms"] += duration_ms or 0
        self.metrics["tools"].append({"id": call_id, "tool": tool, "status": operation.status,
                                      "started_ms": operation.elapsed_ms, "finished_ms": self.report.elapsed_ms(),
                                      "duration_ms": duration_ms})
        if ok and tool.startswith("browser_") and result:
            self.links.collect_text(result)
        if ok and tool in {"browser_snapshot", "browser_find"} and isinstance(result, str):
            self.readings[call_id] = result.casefold()

    # --- Result ------------------------------------------------------------------------

    def accept(self, outcome):
        """Final message, products and verified cart changes from the agent's outcome."""
        if outcome.result is None:
            return outcome.answer
        self.report.products, self.cart_changes = result_lists(
            outcome.result, self.approvals.history, self.links, self.approval_windows, self.metrics["tools"],
            self.readings)
        return outcome.result.answer + self.unverified_note()

    def unverified_note(self) -> str:
        """The answer may claim changes the session could not confirm; say so in the app."""
        verified = {change.approval_id for change in self.cart_changes}
        missing = [entry for entry in self.approvals.history if entry.status == "approved" and entry.id not in verified]
        if not missing:
            return ""
        self.metrics["violations"].append("unverified_change")
        if self.log:
            self.log.step(f"Guardrail: {len(missing)} operação(ões) aprovada(s) sem verificação no carrinho")
        items = ", ".join(approval_text(entry.proposal.model_dump(mode="json")) for entry in missing)
        return (f"\n\nAtenção: o Call2Cart não conseguiu confirmar no carrinho estas operações aprovadas: {items}. "
                "Verifica o carrinho no website.")

    def summary_lines(self) -> list[str]:
        lines = [f"Duração: {round(self.report.elapsed_ms() / 1000)} s · {self.metrics['mcp_calls']} chamadas a ferramentas"]
        if self.error_code:
            lines.append(f"Categoria do erro: {self.error_code}")
        for change in self.cart_changes:
            lines.append(f"Alteração verificada: {change.operation} {change.name or 'carrinho'} → quantidade final {change.quantity_after}")
        tokens = self.metrics.get("tokens") or {}
        if tokens.get("totalTokens"):
            lines.append(f"Tokens: {tokens['totalTokens']}")
        if self.metrics["violations"]:
            lines.append(f"Guardrails acionadas: {', '.join(self.metrics['violations'])}")
        return lines


async def wait_for_agent(job: Job, work: asyncio.Task, cancellation: asyncio.Task, timeout: float) -> set:
    """Wait for the agent, a cancellation or the timeout; time waiting for a human is not counted."""
    remaining = timeout
    while True:
        job.approvals.changed.clear()
        waiting = job.approvals.pending is not None
        changed = asyncio.create_task(job.approvals.changed.wait())
        start = asyncio.get_running_loop().time()
        try:
            done, _ = await asyncio.wait({work, cancellation, changed}, timeout=None if waiting else remaining,
                                         return_when=asyncio.FIRST_COMPLETED)
        finally:
            changed.cancel()
            with suppress(asyncio.CancelledError):
                await changed
        if not waiting:
            remaining -= asyncio.get_running_loop().time() - start
        if work in done or cancellation in done or not done:
            return done


async def run_job(job: Job, lock: asyncio.Lock, settings: Settings):
    job.start_logging()
    # A log directory failure must not prevent the agent from getting a workspace.
    temporary = TemporaryDirectory(prefix="call2cart-run-") if not job.log.ready else None
    workspace = Path(temporary.name) if temporary else job.log.directory
    status, message = "error", "Não foi possível concluir o pedido."
    work = cancellation = None
    try:
        job.agent = build_agent(job.model, settings, workspace, job)
        if job.internal_url:
            job.agent.approval_env = {"CALL2CART_APPROVAL_URL": job.internal_url,
                                      "CALL2CART_APPROVAL_TOKEN": job.approval_secret}
        work = asyncio.create_task(job.agent.execute(job.report.request))
        cancellation = asyncio.create_task(job.cancel.wait())
        done = await wait_for_agent(job, work, cancellation, settings.task_timeout)
        if cancellation in done:
            await job.agent.interrupt()
            if not job.error_code:
                status, message = "cancelled", "O pedido foi cancelado."
        elif work in done:
            outcome = await work
            if outcome.status == "interrupted":
                status, message = "cancelled", "O pedido foi interrompido."
            else:
                status, message = "completed", job.accept(outcome)
        else:
            job.error_code = "execution_timeout"
            message = "O pedido excedeu o tempo máximo de execução."
            await job.agent.interrupt()
    except asyncio.CancelledError:
        status, message = "cancelled", "O backend interrompeu o pedido."
        if job.agent:
            await job.agent.interrupt()
    except AgentError as error:
        job.error_code, message = error.code, str(error)
    except Exception:
        job.error_code = "integration_error"
    finally:
        await finish_job(job, lock, status, message, work, cancellation, temporary)


async def finish_job(job: Job, lock: asyncio.Lock, status, message, work, cancellation, temporary):
    job.approvals.cancel()
    for task in (cancellation, work):
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await task
    try:
        if job.agent:
            await job.agent.close()
    except Exception:
        status, message, job.error_code = "error", "Falha ao encerrar os recursos do agente.", "cleanup_failed"
    for operation in job.operations.values():
        if operation.status == "running":
            job.log.step(f"Interrompido: {operation.description}")
            operation.status = "cancelled" if status == "cancelled" else "error"
            operation.description = "Operação interrompida."
    job.report.operations = [Activity(elapsed_ms=operation.elapsed_ms, description=operation.description)
                             for operation in job.operations.values()]
    job.result = job.report.finish(job.id, status, message)
    job.result.cart_changes = job.cart_changes
    job.status = status
    agent_metrics = job.agent.metrics if job.agent else {}
    job.metrics.update(agent_metrics, model_id=job.model.id, duration_ms=job.report.elapsed_ms(), status=status,
                       error_code=job.error_code, resources_closed=bool(job.agent and job.agent.closed),
                       approvals=[entry.model_dump(mode="json") for entry in job.approvals.history])
    try:
        job.log.finish(status, message, job.summary_lines(), job.metrics)
    finally:
        if temporary:
            with suppress(OSError):
                temporary.cleanup()
        lock.release()
