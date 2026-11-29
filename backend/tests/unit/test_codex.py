"""Protocol/process tests with an actual local fixture subprocess, never the service."""

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.codex.app_server import AppServer
from agents.codex.config import CodexError, Settings
from api.routes.agent import Job, run_job


FIXTURE = Path(__file__).parents[1] / "support" / "fake_codex.py"


class CodexTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = Settings(startup_timeout=2, rpc_timeout=2, task_timeout=5,
                                 cancel_timeout=0.3, cleanup_timeout=2)

    def client(self, scenario="normal", callback=lambda *args: None):
        return AppServer(self.settings, Path(self.temp.name), callback,
                         command=[sys.executable, str(FIXTURE), scenario])

    async def wait_for(self, predicate):
        async with asyncio.timeout(4):
            while not predicate():
                await asyncio.sleep(0.01)

    async def run_fixture(self, scenario="normal", cancel=False, settings=None):
        job = Job("Pedido de teste")
        client = AppServer(settings or self.settings, Path(self.temp.name), job.event,
                           command=[sys.executable, str(FIXTURE), scenario])
        lock = asyncio.Lock()
        await lock.acquire()
        with patch("api.routes.agent.AppServer", return_value=client), patch("api.routes.agent.LOG_ROOT", Path(self.temp.name)):
            task = asyncio.create_task(run_job(job, lock, settings or self.settings))
            if cancel:
                await self.wait_for(lambda: any(op.tool for op in job.operations.values()))
                job.status = "cancelling"
                job.cancel.set()
                self.assertIsNone(job.result)
                self.assertTrue(lock.locked())
            await task
        self.assertFalse(lock.locked())
        self.assertTrue(client.closed)
        self.assertIsNotNone(client.process.returncode)
        summary = (job.log.directory / "resumo.md").read_text(encoding="utf-8")
        everything = "".join(path.read_text(encoding="utf-8") for path in job.log.directory.rglob("*") if path.is_file())
        self.assertIn("## Resultado", summary)
        self.assertNotIn("DO_NOT_EXPOSE", summary)  # Arguments/commentary only in detalhe/.
        self.assertNotIn("SECRET_ERROR", everything)  # Native error messages are never stored.
        return job

    async def test_handshake_events_final_answer_and_redacted_diagnostics(self):
        job = await self.run_fixture()
        self.assertEqual(job.status, "completed")
        self.assertEqual(job.result.description, "Resposta simulada pública.")
        self.assertEqual(len([op for op in job.operations.values() if op.tool]), 1)
        self.assertEqual(job.metrics["mcp_calls"], 1)
        self.assertEqual(job.metrics["tokens"]["inputTokens"], 12)
        public = job.progress().model_dump_json()
        diagnostics = json.dumps(job.metrics)
        self.assertNotIn("DO_NOT_EXPOSE", public + diagnostics)
        self.assertNotIn("WRONG_THREAD", public)

    async def test_responses_are_correlated_when_delivered_in_reverse_order(self):
        client = self.client("turn_hang")
        work = asyncio.create_task(client.execute("test"))
        try:
            await self.wait_for(lambda: client.turn_id)
            first, second = await asyncio.gather(client.request("echo/first", {}), client.request("echo/second", {}))
            self.assertEqual((first["value"], second["value"]), ("first", "second"))
            await client.interrupt()
            self.assertEqual(await work, "interrupted")
        finally:
            work.cancel()
            await client.close()

    async def test_cancel_interrupts_before_exposing_terminal_status(self):
        job = await self.run_fixture("turn_hang", cancel=True)
        self.assertEqual(job.status, "cancelled")
        self.assertIn("interrupt_ack_ms", job.metrics)
        self.assertEqual(next(op.status for op in job.operations.values() if op.tool), "cancelled")

    async def test_cancel_without_ack_forces_cleanup(self):
        job = await self.run_fixture("interrupt_hang", cancel=True)
        self.assertEqual(job.status, "cancelled")
        self.assertNotIn("interrupt_ack_ms", job.metrics)

    async def test_cancel_during_handshake(self):
        job = Job("test")
        job.cancel.set()
        client = self.client("handshake_hang", job.event)
        lock = asyncio.Lock()
        await lock.acquire()
        with patch("api.routes.agent.AppServer", return_value=client), patch("api.routes.agent.LOG_ROOT", Path(self.temp.name)):
            await run_job(job, lock, self.settings)
        self.assertEqual(job.status, "cancelled")
        self.assertTrue(client.closed)

    async def test_timeout_is_an_error_not_user_cancellation(self):
        settings = Settings(startup_timeout=2, rpc_timeout=2, task_timeout=0.3,
                            cancel_timeout=0.1, cleanup_timeout=2)
        job = await self.run_fixture("turn_hang", settings=settings)
        self.assertEqual(job.status, "error")
        self.assertEqual(job.error_code, "execution_timeout")

    async def test_handshake_timeout(self):
        client = self.client("handshake_hang")
        try:
            with self.assertRaises(CodexError) as raised:
                await client.execute("test")
            self.assertEqual(raised.exception.code, "communication_timeout")
        finally:
            await client.close()

    async def test_process_exit_zero_is_not_task_success_and_lock_is_released(self):
        job = await self.run_fixture("crash")
        self.assertEqual(job.status, "error")
        self.assertEqual(job.error_code, "process_exit")
        recovered = await self.run_fixture()
        self.assertEqual(recovered.status, "completed")

    async def test_protocol_error_is_sanitized(self):
        job = await self.run_fixture("protocol_error")
        self.assertEqual(job.error_code, "protocol_error")
        self.assertNotIn("SECRET_ERROR", job.progress().model_dump_json())

    async def test_turn_failure_and_tool_failure_are_distinct(self):
        job = await self.run_fixture("turn_error")
        self.assertEqual(job.status, "error")
        self.assertEqual(job.error_code, "execution")
        job = await self.run_fixture("tool_error")
        self.assertEqual(job.metrics["mcp_failed"], 1)
        self.assertEqual(next(op.status for op in job.operations.values() if op.tool), "error")

    async def test_unsafe_tool_catalog_fails_before_turn_start(self):
        job = await self.run_fixture("unsafe_catalog")
        self.assertEqual(job.error_code, "mcp_configuration")
        self.assertNotIn("turn_start_ms", job.metrics)

    async def test_authentication_must_be_chatgpt(self):
        job = await self.run_fixture("wrong_auth")
        self.assertEqual(job.error_code, "authentication")

    async def test_process_tree_kills_descendant_after_root_crash(self):
        children = []
        def event(method, params):
            if method == "fixture/child":
                children.append(params["pid"])
        client = self.client("with_child", event)
        work = asyncio.create_task(client.execute("test"))
        try:
            await self.wait_for(lambda: children)
            client.process.kill()
            await client.close()
            self.assertTrue(client.closed)
            if os.name == "nt":
                import ctypes
                from ctypes import wintypes
                kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel.OpenProcess.restype = wintypes.HANDLE
                kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
                kernel.CloseHandle.argtypes = [wintypes.HANDLE]
                handle = kernel.OpenProcess(0x1000, False, children[0])
                if handle:
                    code = wintypes.DWORD()
                    kernel.GetExitCodeProcess(handle, ctypes.byref(code))
                    kernel.CloseHandle(handle)
                    self.assertNotEqual(code.value, 259)  # STILL_ACTIVE
        finally:
            work.cancel()
            try:
                await work
            except (asyncio.CancelledError, CodexError):
                pass
            await client.close()
