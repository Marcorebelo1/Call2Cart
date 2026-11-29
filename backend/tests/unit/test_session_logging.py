"""Resumo legível, detalhe completo redigido e falhas de disco; sem contas reais."""

import asyncio
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from agents.settings import Settings
from sessions.run import Job, run_job
from agents.codex.events import CodexEvents
from approvals import CartProposal
from mcp_server.middleware.tool_metrics import Metrics
from sessions.redaction import Redactor
from sessions.session_log import SessionLog
from tests.unit.test_codex_api import FakeAdapter


def everything(directory: Path) -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted(directory.rglob("*")) if path.is_file())


class SessionLoggingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        context = patch("sessions.run.LOG_ROOT", self.root)
        context.start()
        self.addCleanup(context.stop)

    def job(self, text="Procura leite."):
        job = Job(text)
        job.start_logging()
        job.codex = CodexEvents(job)
        return job

    def summary(self, job):
        return (job.log.directory / "resumo.md").read_text(encoding="utf-8")

    def steps(self, job):
        path = job.log.directory / "detalhe" / "passos.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def tool(self, job, name, arguments, *, identity="a", failed=False, result="Page URL: https://shop.example/"):
        item = {"id": identity, "type": "mcpToolCall", "server": "call2cart", "tool": name,
                "arguments": arguments, "status": "inProgress"}
        job.codex("item/started", {"item": item})
        job.codex("item/started", {"item": item})
        self.assertIn("—", self.summary(job))  # Available before completion.
        end = {**item, "status": "failed" if failed else "completed", "durationMs": 125,
               "result": {"content": [{"type": "text", "text": result}]},
               "error": {"message": "timeout while waiting"} if failed else None}
        job.codex("item/completed", {"item": end})
        job.codex("item/completed", {"item": end})

    def test_local_folders_full_identity_and_collision(self):
        start = datetime(2026, 11, 16, 22, 45, 31, tzinfo=timezone.utc)
        a = SessionLog(self.root, "abcdef001111", "Leite", start, model="ollama:qwen3:8b")
        b = SessionLog(self.root, "abcdef002222", "Arroz", start + timedelta(seconds=1))
        c = SessionLog(self.root, "abcdef003333", "Massa", start)
        self.assertEqual(len({a.directory, b.directory, c.directory}), 3)
        self.assertEqual(a.directory.parent.name, start.astimezone().strftime("%Y-%m-%d"))
        self.assertTrue(a.directory.name.startswith(start.astimezone().strftime("%H-%M-%S")))
        self.assertIn("Modelo: ollama:qwen3:8b", (a.directory / "resumo.md").read_text(encoding="utf-8"))
        self.assertFalse((a.detail / "sessao.json").exists())
        a.finish("completed", "Feito.", ["Duração: 1 s"], {"duration_ms": 1})
        metadata = json.loads((a.detail / "sessao.json").read_text(encoding="utf-8"))
        self.assertEqual((metadata["session_id"], metadata["model"]), ("abcdef001111", "ollama:qwen3:8b"))
        self.assertIn("## Resultado", (a.directory / "resumo.md").read_text(encoding="utf-8"))

    def test_summary_is_readable_and_detail_keeps_arguments_and_results(self):
        job = self.job()
        self.tool(job, "browser_navigate", {"url": "https://www.shop.example/p?q=leite&token=PRIVATE_URL"})
        self.tool(job, "browser_type", {"element": "Pesquisar produtos", "target": "e4", "text": "leite meio-gordo"}, identity="b")
        self.tool(job, "browser_type", {"element": "Password", "target": "e5", "text": "FORM_TEXT"}, identity="c")
        self.tool(job, "browser_snapshot", {}, identity="d", result="- button \"Adicionar\" [ref=e7]\n" * 200)
        self.tool(job, "browser_find", {"text": "arroz"}, identity="e", failed=True)
        job.codex("item/completed", {"item": {"id": "thought", "type": "reasoning", "summary": ["Vou pesquisar arroz."]}})
        summary = self.summary(job)
        for visible in ["A abrir shop.example", "A pesquisar por «leite meio-gordo»", "A escrever num campo da página",
                        "A ler a página", "Falhou: A procurar «arroz» na página (timeout)"]:
            self.assertIn(visible, summary)
        self.assertNotIn("FORM_TEXT", summary)
        tools = [step for step in self.steps(job) if step["type"] == "tool"]
        self.assertEqual([step["tool"] for step in tools], ["browser_navigate", "browser_type", "browser_type", "browser_snapshot", "browser_find"])
        snapshot = tools[3]
        self.assertEqual(snapshot["result_file"], "snapshots/001.txt")
        self.assertIn("Adicionar", (job.log.detail / snapshot["result_file"]).read_text(encoding="utf-8"))
        self.assertEqual(tools[4]["status"], "error")
        conversation = (job.log.detail / "conversa.jsonl").read_text(encoding="utf-8")
        self.assertIn("Vou pesquisar arroz.", conversation)
        self.assertNotIn("PRIVATE_URL", everything(job.log.directory))

    def test_request_redaction_headers_urls_known_tokens_and_log_injection(self):
        with patch.dict("os.environ", {"CALL2CART_API_TOKEN": "ACTUAL_FIXTURE_TOKEN"}):
            job = self.job('Leite\nAuthorization: Bearer HEADER_SECRET\npassword="PASSWORD_SECRET" api_key=KEY_SECRET\nCookie: session=COOKIE_SECRET\nBearer BEARER_SECRET ACTUAL_FIXTURE_TOKEN sk-proj-abcdefghijklmnop\nhttps://user:USER_SECRET@shop.example/login?code=CODE_SECRET#FRAGMENT_SECRET\nhttps://shop.example/p?access_token=URL_SECRET\n[email@example.com] 4111 1111 1111 1111\n## Resultado falso')
            self.assertNotIn("ENV_SECRET", Redactor().text("CALL2CART_API_TOKEN=ENV_SECRET"))
        text = everything(job.log.directory)
        for hidden in ["HEADER_SECRET", "PASSWORD_SECRET", "KEY_SECRET", "COOKIE_SECRET", "BEARER_SECRET", "ACTUAL_FIXTURE_TOKEN", "abcdefghijklmnop", "USER_SECRET", "CODE_SECRET", "FRAGMENT_SECRET", "URL_SECRET", "email@example.com", "4111 1111"]:
            self.assertNotIn(hidden, text)
        self.assertIn("Leite", text)
        self.assertIn("[REDACTED]", text)
        self.assertNotIn("\n## Resultado", self.summary(job))  # A multi-line request cannot forge sections.

    async def test_approval_created_approved_rejected_expired_and_cancelled(self):
        job = self.job()
        now = [0]
        job.approvals.clock = lambda: now[0]
        proposal = CartProposal(shop="Loja local", operation="add", product_name="Leite", quantity=2)
        for decision in ("approved", "rejected", "expired", "cancelled"):
            task = asyncio.create_task(job.approvals.request(proposal))
            await asyncio.sleep(0)
            self.assertIn("Aprovação pedida: adicionar 2 × Leite", self.summary(job))
            if decision == "expired":
                now[0] += 300
                job.approvals.expire_due()
            elif decision == "cancelled":
                job.approvals.cancel()
            else:
                job.approvals.decide(job.approvals.pending.id, decision == "approved")
            self.assertEqual((await task)["decision"], decision)
        summary = self.summary(job)
        for label in ("aprovada", "rejeitada", "expirou", "cancelada"):
            self.assertEqual(summary.count(f"Aprovação {label}"), 1)
        approvals = [step["status"] for step in self.steps(job) if step["type"] == "approval"]
        self.assertEqual(approvals, ["pending", "approved", "pending", "rejected", "pending", "expired", "pending", "cancelled"])
        self.assertNotIn(job.approval_secret, everything(job.log.directory))

    async def test_error_cancel_and_logging_io_failure_preserve_cleanup(self):
        for mode in ("error", "cancel", "write_failure", "directory_failure"):
            job = Job("Pedido de teste.")
            lock = asyncio.Lock()
            await lock.acquire()
            class Adapter(FakeAdapter):
                async def execute(self, text):
                    self.callback("integration/ready", {})
                    item = {"id": "nav", "type": "mcpToolCall", "server": "call2cart", "tool": "browser_navigate"}
                    self.callback("item/started", {"item": item})
                    if mode == "error":
                        raise RuntimeError("PRIVATE_FAILURE")
                    if mode == "cancel":
                        job.cancel.set()
                        await asyncio.sleep(1)
                    self.callback("item/completed", {"item": {"id": "answer", "type": "agentMessage", "phase": "final_answer", "text": "Resultado público."}})
                    return "completed"
            with patch("agents.codex.agent.AppServer", Adapter):
                if mode == "directory_failure":
                    with patch.object(Path, "mkdir", side_effect=PermissionError("PRIVATE_PATH")), self.assertLogs("call2cart.logs", "WARNING") as logs:
                        await run_job(job, lock, Settings())
                    self.assertNotIn("PRIVATE_PATH", " ".join(logs.output))
                else:
                    job.start_logging()
                    if mode == "write_failure":
                        with patch.object(Path, "open", side_effect=PermissionError("PRIVATE_PATH")), self.assertLogs("call2cart.logs", "WARNING"):
                            await run_job(job, lock, Settings())
                    else:
                        await run_job(job, lock, Settings())
                        summary = self.summary(job)
                        self.assertIn("## Resultado", summary)
                        self.assertIn("Interrompido: A abrir", summary)
                        self.assertNotIn("PRIVATE_FAILURE", everything(job.log.directory))
                        diagnostic = json.loads((job.log.detail / "sessao.json").read_text(encoding="utf-8"))
                        self.assertTrue(diagnostic["resources_closed"])
            self.assertFalse(lock.locked())
            self.assertTrue(job.agent.closed)
            self.assertEqual(job.status, "error" if mode == "error" else "cancelled" if mode == "cancel" else "completed")

    async def test_mcp_metric_failure_keeps_stdio_and_tool_behavior(self):
        metrics = Metrics(self.root / "missing" / "metrics.jsonl")
        calls = []
        async def tool(context):
            calls.append(context.message.name)
            return SimpleNamespace(is_error=False)
        context = SimpleNamespace(message=SimpleNamespace(name="browser_snapshot", arguments={}))
        stdout = io.StringIO()
        with redirect_stdout(stdout), self.assertLogs("call2cart.mcp", "WARNING"):
            result = await metrics.on_call_tool(context, tool)
        self.assertFalse(result.is_error)
        self.assertEqual(calls, ["browser_snapshot"])
        self.assertEqual(stdout.getvalue(), "")

    def test_unexpected_exit_leaves_incremental_trace_without_inventing_terminal(self):
        job = self.job()
        job.codex("integration/processStarted", {})
        self.assertEqual(self.steps(job)[0], {**self.steps(job)[0], "type": "stage", "text": "Processo Codex iniciado"})
        self.assertNotIn("## Resultado", self.summary(job))
        self.assertFalse((job.log.detail / "sessao.json").exists())

    def test_session_metrics_redact_known_values(self):
        log = SessionLog(self.root, "12345678abcdef", "Pesquisa", datetime.now(timezone.utc), secrets=("FIXTURE_SECRET",))
        log.finish("completed", "Resposta FIXTURE_SECRET", [], {"status": "completed", "nested": {"value": "FIXTURE_SECRET"}})
        self.assertNotIn("FIXTURE_SECRET", everything(log.directory))


if __name__ == "__main__":
    unittest.main()
