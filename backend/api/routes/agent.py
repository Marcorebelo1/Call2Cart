"""Sessões HTTP Codex, progresso, resultados e aprovações do carrinho."""

import asyncio
import secrets
import ipaddress
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from sessions.models import Activity, SessionReport, SessionSummary
from sessions.activity import approval_text, describe
from sessions.redaction import error_signal
from sessions.session_log import SessionLog
from agents.codex.app_server import AppServer
from agents.codex.config import CodexError, Settings
from agents.results import ObservedLinks, decode_result, result_lists
from api.auth import authorize
from approvals import Approval, ApprovalBroker, ApprovalConflict, CartProposal


router = APIRouter(prefix="/agent/codex/sessions", tags=["Codex"], dependencies=[Depends(authorize)])
internal_router = APIRouter(prefix="/_internal/cart", include_in_schema=False)
LOG_ROOT = Path(__file__).resolve().parents[2] / "logs"
APPROVAL_LABELS = {"approved": "aprovada; execução ainda por verificar", "rejected": "rejeitada",
                   "expired": "expirou", "cancelled": "cancelada"}


class CodexQuery(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    text: str = Field(min_length=1, max_length=2000)


class Operation(BaseModel):
    id: str
    elapsed_ms: int
    description: str
    status: Literal["running", "completed", "error", "cancelled"]
    tool: str | None = None
    duration_ms: int | None = None


class Progress(BaseModel):
    id: str
    status: Literal["running", "waiting_approval", "cancelling", "completed", "error", "cancelled"]
    operations: list[Operation]
    session: SessionSummary | None = None
    run_id: str
    error_code: str | None = None
    pending_approval: Approval | None = None
    approvals: list[Approval] = Field(default_factory=list)


class Job:
    def __init__(self, text: str):
        self.id = uuid4().hex
        self.report = SessionReport(text)
        self.status = "running"
        self.operations: dict[str, Operation] = {}
        self.seen = set()
        self.result = None
        self.answer = ""
        self.error_code = None
        self.links = ObservedLinks()
        self.approval_windows = {}
        self.cart_changes = []
        self.cancel = asyncio.Event()
        self.task = None
        self.client = None
        self.internal_url = None
        self.approval_secret = secrets.token_urlsafe(32)
        self.approvals = ApprovalBroker(self.approval_changed)
        self.metrics = {"mcp_calls": 0, "mcp_completed": 0, "mcp_failed": 0, "mcp_duration_ms": 0, "tools": []}
        self.log = None
        self.logged_approvals = {}
        self.tool_arguments = {}

    def start_logging(self):
        if self.log is None:
            self.log = SessionLog(LOG_ROOT, self.id, self.report.request, self.report.started_at,
                                  model="codex", secrets=(self.approval_secret,))

    def progress(self):
        pending = self.approvals.pending
        return Progress(id=self.id, status=self.status, operations=list(self.operations.values()),
                        session=self.result, run_id=f"codex-{self.id}", error_code=self.error_code,
                        pending_approval=pending, approvals=self.approvals.history)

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
            if self.logged_approvals.get(entry.id) == entry.status:
                continue
            self.logged_approvals[entry.id] = entry.status
            if not self.log:
                continue
            proposal = entry.proposal.model_dump(mode="json")
            if entry.status == "pending":
                self.log.step(f"Aprovação pedida: {approval_text(proposal)}")
                self.log.event("approval", approval_id=entry.id, status="pending", proposal=proposal)
            else:
                elapsed = self.report.elapsed_ms() - self.approval_windows.get(entry.id, {}).get("requested", self.report.elapsed_ms())
                self.log.step(f"Aprovação {APPROVAL_LABELS[entry.status]} ({round(elapsed / 1000)} s)")
                self.log.event("approval", approval_id=entry.id, status=entry.status, wait_ms=elapsed)

    def event(self, method: str, params: dict):
        stages = {"integration/starting": "A iniciar Codex app-server",
                  "integration/processStarted": "Processo Codex iniciado",
                  "integration/initialized": "Protocolo Codex inicializado",
                  "integration/ready": "Catálogo MCP disponível",
                  "integration/turnStarted": "Execução iniciada",
                  "integration/interruptRequested": "Interrupção solicitada ao Codex",
                  "integration/closing": "A encerrar os recursos do Codex e MCP",
                  "integration/closed": "Recursos do Codex e MCP encerrados"}
        if self.log and method in stages and (method, "") not in self.seen:
            self.seen.add((method, ""))
            self.log.event("stage", text=stages[method])
        if self.log and method == "integration/approvalDenied" and (method, "") not in self.seen:
            self.seen.add((method, ""))
            self.log.step("Erro: pedido de permissão nativo do Codex recusado")
        if params.get("threadId") and method in {"turn/started", "item/started", "item/completed"}:
            self.metrics.setdefault("first_event_ms", self.report.elapsed_ms())
        if method == "integration/ready":
            self.operations["ready"] = Operation(id="ready", elapsed_ms=self.report.elapsed_ms(),
                                                 description="Ligação ao Codex estabelecida.", status="completed")
        if method == "integration/approvalDenied":
            self.error_code = "unsupported_approval"
        item = params.get("item", {})
        identity = item.get("id")
        if not identity or method not in {"item/started", "item/completed"}:
            if method == "thread/tokenUsage/updated":
                self.metrics["tokens"] = params.get("tokenUsage", {}).get("total", {})
            return
        if (method, identity) in self.seen:
            return
        self.seen.add((method, identity))
        if self.log and method == "item/completed" and item.get("type") in {"reasoning", "agentMessage"}:
            self.log.message("codex", item={key: value for key, value in item.items() if key != "id"})
        if item.get("type") == "agentMessage":
            # Only the final answer is public; never relay reasoning/commentary deltas.
            if method == "item/completed" and item.get("phase") == "final_answer":
                self.answer = item.get("text", "")[:200000]
            return
        if item.get("type") != "mcpToolCall":
            return
        if item.get("server") != "call2cart":
            self.error_code = "unexpected_tool"
            self.cancel.set()
            return
        self.metrics.setdefault("first_tool_ms", self.report.elapsed_ms())
        tool = item.get("tool", "")
        arguments = self.tool_arguments.setdefault(identity, item.get("arguments"))
        description = describe(tool, arguments)
        if method == "item/started" and self.log:
            self.log.step(description)
        operation = self.operations.get(identity)
        if operation is None:
            operation = Operation(id=identity, elapsed_ms=self.report.elapsed_ms(), description=description,
                                  tool=tool, status="running")
            self.operations[identity] = operation
            self.metrics["mcp_calls"] += 1
        if method == "item/completed":
            failed = item.get("status") != "completed" or bool(item.get("error"))
            error = item["error"].get("message") if isinstance(item.get("error"), dict) else None
            if self.log:
                if failed:
                    self.log.step(f"Falhou: {description} ({error_signal(error)})")
                self.log.tool(identity, tool, arguments, status="error" if failed else "ok",
                              duration_ms=item.get("durationMs"), result=result_text(item.get("result")), error=error)
            operation.status = "error" if failed else "completed"
            operation.description = f"Falhou: {description}" if failed else description
            operation.duration_ms = item.get("durationMs")
            self.metrics["mcp_completed"] += 1
            self.metrics["mcp_failed"] += int(failed)
            self.metrics["mcp_duration_ms"] += item.get("durationMs") or 0
            self.metrics["tools"].append({"id": identity, "tool": tool, "status": operation.status,
                                         "started_ms": operation.elapsed_ms, "finished_ms": self.report.elapsed_ms(),
                                         "duration_ms": operation.duration_ms})
            if not failed and tool.startswith("browser_") and isinstance(item.get("result"), dict):
                self.links.collect(item["result"])


def result_text(result) -> str | None:
    if not isinstance(result, dict):
        return None
    parts = [part.get("text") for part in result.get("content", []) if isinstance(part, dict) and part.get("type") == "text"]
    return "\n".join(part for part in parts if isinstance(part, str))


def summary_lines(job: Job) -> list[str]:
    lines = [f"Duração: {round(job.report.elapsed_ms() / 1000)} s · {job.metrics['mcp_calls']} chamadas a ferramentas"]
    if job.error_code:
        lines.append(f"Categoria do erro: {job.error_code}")
    for change in job.cart_changes:
        lines.append(f"Alteração verificada: {change.operation} {change.name or 'carrinho'} → quantidade final {change.quantity_after}")
    tokens = job.metrics.get("tokens") or {}
    if tokens.get("totalTokens"):
        lines.append(f"Tokens: {tokens['totalTokens']}")
    return lines


async def run_job(job: Job, lock: asyncio.Lock, settings: Settings):
    job.start_logging()
    # A log directory failure must not prevent the agent from getting a workspace.
    temporary = TemporaryDirectory(prefix="call2cart-run-") if not job.log.ready else None
    output = Path(temporary.name) if temporary else job.log.directory
    job.client = AppServer(settings, output, job.event)
    if job.internal_url:
        job.client.approval_env = {"CALL2CART_APPROVAL_URL": job.internal_url,
                                   "CALL2CART_APPROVAL_TOKEN": job.approval_secret}
    work = asyncio.create_task(job.client.execute(job.report.request))
    cancellation = asyncio.create_task(job.cancel.wait())
    status, message = "error", "Não foi possível concluir o pedido com o Codex."
    try:
        # The human's five-minute window does not consume the execution budget.
        remaining = settings.task_timeout
        while True:
            job.approvals.changed.clear()
            waiting = job.approvals.pending is not None
            changed = asyncio.create_task(job.approvals.changed.wait())
            start_time = asyncio.get_running_loop().time()
            try:
                done, _ = await asyncio.wait({work, cancellation, changed}, timeout=None if waiting else remaining,
                                             return_when=asyncio.FIRST_COMPLETED)
            finally:
                changed.cancel()
                with suppress(asyncio.CancelledError):
                    await changed
            if not waiting:
                remaining -= asyncio.get_running_loop().time() - start_time
            if work in done or cancellation in done or not done:
                break
        if cancellation in done:
            await job.client.interrupt()
            if job.error_code:
                status = "error"
            else:
                status, message = "cancelled", "O pedido foi cancelado."
        elif work in done:
            turn_status = await work
            if turn_status == "interrupted":
                status, message = "cancelled", "O pedido foi interrompido."
            elif job.answer.strip():
                status, message = "completed", job.answer
                try:
                    result = decode_result(job.answer)
                except ValueError:
                    raise CodexError("invalid_result", "O agente não devolveu um resultado válido para o resumo.") from None
                if result:
                    message = result.answer
                    job.report.products, job.cart_changes = result_lists(
                        result, job.approvals.history, job.links, job.approval_windows, job.metrics["tools"])
            else:
                raise CodexError("missing_answer", "O Codex terminou sem uma resposta final.")
        else:
            job.error_code = "execution_timeout"
            message = "O pedido excedeu o tempo máximo de execução."
            await job.client.interrupt()
    except asyncio.CancelledError:
        status, message = "cancelled", "O backend interrompeu o pedido."
        await job.client.interrupt()
    except CodexError as error:
        job.error_code, message = error.code, str(error)
    except Exception:
        job.error_code = "integration_error"
    finally:
        job.approvals.cancel()
        cancellation.cancel()
        work.cancel()
        for task in (cancellation, work):
            with suppress(asyncio.CancelledError, Exception):
                await task
        try:
            await job.client.close()
        except Exception:
            status, message, job.error_code = "error", "Falha ao encerrar os recursos do Codex.", "cleanup_failed"
        for operation in job.operations.values():
            if operation.status == "running":
                job.log.step(f"Interrompido: {operation.description}")
                operation.status = "cancelled" if status == "cancelled" else "error"
                operation.description = "Operação interrompida."
        job.report.operations = []
        for operation in job.operations.values():
            job.report.operations.append(Activity(elapsed_ms=operation.elapsed_ms, description=operation.description))
        job.result = job.report.finish(job.id, status, message)
        job.result.cart_changes = job.cart_changes
        job.status = status
        job.metrics.update(job.client.metrics, duration_ms=job.report.elapsed_ms(), status=status,
                           error_code=job.error_code, resources_closed=job.client.closed,
                           approvals=[entry.model_dump(mode="json") for entry in job.approvals.history])
        try:
            job.log.finish(status, message, summary_lines(job), job.metrics)
        finally:
            if temporary:
                with suppress(OSError):
                    temporary.cleanup()
            lock.release()


@router.post("", status_code=202, response_model=Progress)
async def start(body: CodexQuery, request: Request):
    state = request.app.state
    if state.codex_lock.locked():
        raise HTTPException(409, detail={"code": "codex_busy", "message": "O Codex está a executar outro pedido."})
    try:
        settings = Settings.from_env()
    except ValueError as error:
        raise HTTPException(503, detail={"code": "codex_configuration", "message": "Configuração Codex inválida."}) from error
    await state.codex_lock.acquire()
    job = Job(body.text)
    job.start_logging()
    job.internal_url = f"http://127.0.0.1:{request.scope['server'][1]}/_internal/cart/{job.id}/request"
    if len(state.codex_jobs) >= 32:
        del state.codex_jobs[next(iter(state.codex_jobs))]
    state.codex_jobs[job.id] = job
    job.task = asyncio.create_task(run_job(job, state.codex_lock, settings))
    return job.progress()


def find_job(session_id: str, request: Request):
    job = request.app.state.codex_jobs.get(session_id)
    if job is None:
        raise HTTPException(404, detail="Sessão Codex indisponível.")
    return job


@router.get("/{session_id}", response_model=Progress)
async def progress(session_id: str, request: Request):
    return find_job(session_id, request).progress()


@router.post("/{session_id}/cancel", response_model=Progress)
async def cancel(session_id: str, request: Request):
    job = find_job(session_id, request)
    if job.status in {"running", "waiting_approval", "cancelling"}:
        if job.status != "cancelling" and job.log:
            job.log.step("Cancelamento pedido pela app")
        job.status = "cancelling"
        job.approvals.cancel()
        job.cancel.set()
    return job.progress()


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: StrictBool


@router.post("/{session_id}/approvals/{approval_id}/decision", response_model=Progress)
async def decide(session_id: str, approval_id: str, body: ApprovalDecision, request: Request):
    job = find_job(session_id, request)
    try:
        job.approvals.decide(approval_id, body.approved)
    except ApprovalConflict as error:
        raise HTTPException(409, detail={"code": "approval_not_pending", "message": str(error)}) from None
    return job.progress()


@internal_router.post("/{session_id}/request")
async def internal_approval(session_id: str, request: Request):
    # Do not trust forwarded headers; this route is never an app/public API.
    try:
        local = request.client and ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        local = False
    if "x-forwarded-for" in request.headers or "forwarded" in request.headers:
        local = False
    job = request.app.state.codex_jobs.get(session_id)
    authorization = request.headers.get("Authorization", "")
    supplied = authorization[7:] if authorization.startswith("Bearer ") else ""
    if not local or job is None or not secrets.compare_digest(supplied, job.approval_secret):
        raise HTTPException(404, detail="Indisponível.")
    if job.cancel.is_set() or job.result is not None or job.approvals.closed:
        raise HTTPException(410, detail="Execução terminada.")
    try:
        proposal = CartProposal.model_validate(await request.json())
    except (ValueError, TypeError):
        raise HTTPException(422, detail="Proposta inválida.") from None
    try:
        return await job.approvals.request(proposal)
    except ApprovalConflict as error:
        raise HTTPException(409, detail=str(error)) from None
