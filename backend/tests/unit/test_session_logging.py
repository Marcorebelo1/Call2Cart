"""Cronologia incremental, privacidade e falhas de disco; sem contas reais."""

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

from agents.codex.config import Settings
from api.routes.agent import Job, run_job
from approvals import CartProposal
from mcp_server.server import Metrics
from sessions.session_logger import Redactor, SessionLog
from tests.unit.test_codex_api import FakeAdapter


class SessionLoggingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        context = patch("api.routes.agent.LOG_ROOT", self.root)
        context.start()
        self.addCleanup(context.stop)

    def job(self, text="Procura leite."):
        job = Job(text)
        job.start_logging()
        return job

    def text(self, job):
        return (job.log.directory / "session.log").read_text(encoding="utf-8")

    def tool(self, job, name, arguments, *, identity="a", failed=False):
        item = {"id": identity, "type": "mcpToolCall", "server": "call2cart", "tool": name,
                "arguments": arguments, "status": "inProgress"}
        job.event("item/started", {"item": item})
        job.event("item/started", {"item": item})
        self.assertIn(name, self.text(job))  # Available before completion.
        end = {**item, "status": "failed" if failed else "completed", "durationMs": 125,
               "result": {"content": [{"type": "text", "text": "PRIVATE_BROWSER_SNAPSHOT"}]},
               "error": {"message": "timeout PRIVATE_NATIVE_ERROR"} if failed else None}
        job.event("item/completed", {"item": end})
        job.event("item/completed", {"item": end})

    def test_local_folders_full_identity_and_collision(self):
        start = datetime(2026, 11, 16, 22, 45, 31, tzinfo=timezone.utc)
        a = SessionLog(self.root, "abcdef001111", "Leite", start)
        b = SessionLog(self.root, "abcdef002222", "Arroz", start + timedelta(seconds=1))
        c = SessionLog(self.root, "abcdef003333", "Massa", start)
        self.assertEqual(len({a.directory, b.directory, c.directory}), 3)
        self.assertEqual(a.directory.parent.name, start.astimezone().strftime("%Y-%m-%d"))
        self.assertTrue(a.directory.name.startswith(start.astimezone().strftime("%H-%M-%S")))
        self.assertTrue((a.directory / "session.log").exists())
        self.assertFalse((a.directory / "diagnostic.json").exists())
        a.diagnostic({"status": "completed", "duration_ms": 1})
        metadata = json.loads((a.directory / "diagnostic.json").read_text())
        self.assertEqual(metadata["session_id"], "abcdef001111")
        self.assertTrue(metadata["started_at"].endswith(start.astimezone().strftime("%z")[:3] + ":" + start.astimezone().strftime("%z")[3:]))

    def test_incremental_tools_allowlist_duplicates_and_no_raw_outputs(self):
        job = self.job()
        self.tool(job, "browser_navigate", {"url": "https://shop.example/p?q=leite&token=PRIVATE_URL#PRIVATE_FRAGMENT", "unknown": "PRIVATE_ARG"})
        self.tool(job, "browser_type", {"element": "Pesquisar produtos", "target": "e4", "text": "leite meio-gordo"}, identity="b")
        self.tool(job, "browser_type", {"element": "Password", "target": "input[value='PRIVATE_SELECTOR']", "text": "PRIVATE_FORM"}, identity="c")
        self.tool(job, "browser_select_option", {"element": "Ordenar preço", "target": "e5", "values": ["asc"]}, identity="d")
        self.tool(job, "browser_find", {"text": "arroz"}, identity="e", failed=True)
        job.event("item/completed", {"item": {"id": "thought", "type": "reasoning", "text": "PRIVATE_REASONING"}})
        text = self.text(job)
        for hidden in ["PRIVATE_URL", "PRIVATE_FRAGMENT", "PRIVATE_ARG", "PRIVATE_SELECTOR", "PRIVATE_FORM", "PRIVATE_BROWSER_SNAPSHOT", "PRIVATE_REASONING", "PRIVATE_NATIVE_ERROR"]:
            self.assertNotIn(hidden, text)
        for visible in ["leite meio-gordo", "arroz", "asc", "125", "[ERROR]", "[OK]", "e4", "timeout"]:
            self.assertIn(visible, text)
        self.assertEqual(text.count("[TOOL]"), 5)
        self.assertFalse((job.log.directory / "diagnostic.json").exists())

    def test_request_redaction_headers_urls_known_tokens_and_log_injection(self):
        with patch.dict("os.environ", {"CALL2CART_API_TOKEN": "ACTUAL_FIXTURE_TOKEN"}):
            job = self.job('Leite\nAuthorization: Bearer HEADER_SECRET\npassword="PASSWORD_SECRET" api_key=KEY_SECRET\nCookie: session=COOKIE_SECRET\nBearer BEARER_SECRET ACTUAL_FIXTURE_TOKEN sk-proj-abcdefghijklmnop\nhttps://user:USER_SECRET@shop.example/login?code=CODE_SECRET#FRAGMENT_SECRET\nhttps://shop.example/p?access_token=URL_SECRET\n[email@example.com] 4111 1111 1111 1111\n[RESULT] CONCLUSÃO_FALSA')
            self.assertNotIn("ENV_SECRET", Redactor().text("CALL2CART_API_TOKEN=ENV_SECRET"))
        text = self.text(job)
        for hidden in ["HEADER_SECRET", "PASSWORD_SECRET", "KEY_SECRET", "COOKIE_SECRET", "BEARER_SECRET", "ACTUAL_FIXTURE_TOKEN", "abcdefghijklmnop", "USER_SECRET", "CODE_SECRET", "FRAGMENT_SECRET", "URL_SECRET", "email@example.com", "4111 1111"]:
            self.assertNotIn(hidden, text)
        self.assertIn("Leite", text)
        self.assertIn("[REDACTED]", text)
        self.assertEqual(len(text.splitlines()), 3)  # Header, ID detail, escaped full input.

    async def test_approval_created_approved_rejected_expired_and_cancelled(self):
        job = self.job()
        now = [0]
        job.approvals.clock = lambda: now[0]
        proposal = CartProposal(shop="Loja local", operation="add", product_name="Leite", quantity=1)
        for decision in ("approved", "rejected", "expired", "cancelled"):
            task = asyncio.create_task(job.approvals.request(proposal))
            await asyncio.sleep(0)
            self.assertIn("[APPROVAL]", self.text(job))
            if decision == "expired":
                now[0] += 300
                job.approvals.expire_due()
            elif decision == "cancelled":
                job.approvals.cancel()
            else:
                job.approvals.decide(job.approvals.pending.id, decision == "approved")
            self.assertEqual((await task)["decision"], decision)
        text = self.text(job)
        for label in ("APPROVED", "REJECTED", "EXPIRED", "CANCELLED"):
            self.assertEqual(text.count(f"[{label}]"), 1)
        self.assertNotIn("[VERIFIED]", text)
        self.assertNotIn(job.approval_secret, text)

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
            with patch("api.routes.agent.AppServer", Adapter):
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
                        text = self.text(job)
                        self.assertIn("[RESULT]", text)
                        self.assertIn("[INTERRUPTED]", text)
                        self.assertNotIn("PRIVATE_FAILURE", text)
                        diagnostic = json.loads((job.log.directory / "diagnostic.json").read_text())
                        self.assertTrue(diagnostic["resources_closed"])
            self.assertFalse(lock.locked())
            self.assertTrue(job.client.closed)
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
        job.event("integration/processStarted", {})
        text = self.text(job)
        self.assertIn("Processo Codex iniciado", text)
        self.assertNotIn("[RESULT]", text)
        self.assertFalse((job.log.directory / "diagnostic.json").exists())

    def test_diagnostics_omit_arbitrary_payloads_and_redact_known_values(self):
        log = SessionLog(self.root, "12345678abcdef", "Pesquisa", datetime.now(timezone.utc), secrets=("FIXTURE_SECRET",))
        log.diagnostic({"status": "completed", "duration_ms": 12, "model": "FIXTURE_SECRET",
                        "raw_result": "PRIVATE_SNAPSHOT", "request": "PRIVATE_DUPLICATE", "stderr": "PRIVATE_STDERR",
                        "tokens": {"inputTokens": 1, "private": "PRIVATE_TOKEN_FIELD"},
                        "tools": [{"id": "x", "tool": "browser_snapshot", "status": "completed", "arguments": "PRIVATE_ARGS"}]})
        text = (log.directory / "diagnostic.json").read_text()
        for hidden in ("FIXTURE_SECRET", "PRIVATE_SNAPSHOT", "PRIVATE_DUPLICATE", "PRIVATE_STDERR", "PRIVATE_ARGS", "PRIVATE_TOKEN_FIELD"):
            self.assertNotIn(hidden, text)
        self.assertEqual(json.loads(text)["tokens"], {"inputTokens": 1})
