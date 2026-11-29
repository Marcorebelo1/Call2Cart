"""HTTP contract, authentication and concurrency without real Codex calls."""

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.main import app
from tests.support.http_server import local_server


class FakeAdapter:
    instances = []
    release = False
    fail = False

    def __init__(self, settings, output, callback, command=None):
        self.callback = callback
        self.closed = False
        self.metrics = {}
        self.interrupted = False
        self.instances.append(self)

    async def execute(self, text):
        self.callback("integration/ready", {})
        self.callback("item/started", {"item": {"id": "a", "type": "mcpToolCall", "server": "call2cart",
                                                       "tool": "browser_snapshot", "status": "inProgress"}})
        while not self.release and not self.interrupted:
            await asyncio.sleep(0.01)
        if self.fail:
            raise RuntimeError("PRIVATE_ERROR")
        if self.interrupted:
            return "interrupted"
        self.callback("item/completed", {"item": {"id": "a", "type": "mcpToolCall", "server": "call2cart",
                                                        "tool": "browser_snapshot", "status": "completed"}})
        self.callback("item/completed", {"item": {"id": "answer", "type": "agentMessage", "phase": "final_answer",
                                                        "text": "Resultado público simulado."}})
        return "completed"

    async def interrupt(self):
        self.interrupted = True

    async def close(self):
        await asyncio.sleep(0.06)
        self.closed = True


class CodexApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.token = "fixture-api-token"
        for context in [patch.dict(os.environ, {"CALL2CART_API_TOKEN": self.token}),
                        patch("agents.codex.agent.AppServer", FakeAdapter), patch("sessions.run.LOG_ROOT", Path(self.temp.name))]:
            context.start()
            self.addCleanup(context.stop)
        FakeAdapter.instances, FakeAdapter.release, FakeAdapter.fail = [], False, False
        self.server = local_server(app)
        self.base = self.server.__enter__()
        self.addCleanup(self.server.__exit__, None, None, None)

    def request(self, path="/agent/sessions", body=None, token=True):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + self.token
        request = Request(self.base + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    def poll(self, session_id):
        import time
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            _, body = self.request(f"/agent/sessions/{session_id}")
            if body["status"] not in {"running", "cancelling"}:
                return body
            time.sleep(0.02)
        self.fail("Session did not become terminal")

    def test_models_come_from_models_toml_in_order(self):
        status, models = self.request("/agent/models")
        self.assertEqual(status, 200)
        self.assertEqual(models[0], {"id": "codex", "label": "Codex", "kind": "codex"})
        self.assertTrue(any(model["kind"] == "ollama" for model in models))
        self.assertEqual(self.request("/agent/models", token=False)[0], 401)

    def test_auth_validation_and_unknown_sessions(self):
        self.assertEqual(self.request("/health", token=False), (200, {"status": "ok"}))
        self.assertEqual(self.request(body={"text": "teste"}, token=False)[0], 401)
        with patch.dict(os.environ, {"CALL2CART_API_TOKEN": ""}):
            self.assertEqual(self.request(body={"text": "teste"})[0], 503)
        with patch.dict(os.environ, {"CALL2CART_API_TOKEN": "another-fixture-token"}):
            self.assertEqual(self.request(body={"text": "teste"})[0], 401)
        for removed in ["/agent/query", "/agent/codex/sessions"]:
            self.assertEqual(self.request(removed, body={"text": "teste"})[0], 404)
        for body in [{}, {"text": " "}, {"text": "a", "mode": "cart"}, {"text": "x" * 2001}, {"text": "a", "model": "ollama:missing"}]:
            self.assertEqual(self.request(body=body)[0], 422)
        self.assertEqual(self.request("/agent/sessions/missing")[0], 404)

    def test_poll_progress_and_complete_only_after_cleanup(self):
        status, initial = self.request(body={"text": "Procura um produto."})
        self.assertEqual(status, 202)
        self.assertEqual((initial["status"], initial["model"], initial["run_id"][:6]), ("running", "codex", "codex-"))
        log = app.state.agent_jobs[initial["id"]].log.directory
        self.assertIn("- Pedido: Procura um produto.", (log / "resumo.md").read_text(encoding="utf-8"))
        self.assertFalse((log / "detalhe" / "sessao.json").exists())
        _, running = self.request(f"/agent/sessions/{initial['id']}")
        self.assertIsNone(running["session"])
        self.assertTrue(any(op["status"] == "running" for op in running["operations"]))
        FakeAdapter.release = True
        final = self.poll(initial["id"])
        self.assertEqual(final["status"], "completed")
        self.assertTrue(FakeAdapter.instances[0].closed)
        self.assertEqual(final["session"]["description"], "Resultado público simulado.")

    def test_concurrency_cancel_and_new_session(self):
        _, first = self.request(body={"text": "primeiro"})
        self.assertEqual(self.request(body={"text": "segundo"})[0], 409)
        status, cancelling = self.request(f"/agent/sessions/{first['id']}/cancel", body={})
        self.assertEqual(cancelling["status"], "cancelling")
        self.assertEqual(self.poll(first["id"])["status"], "cancelled")
        self.assertTrue(FakeAdapter.instances[0].closed)
        FakeAdapter.release = True
        _, second = self.request(body={"text": "recuperado"})
        self.assertEqual(self.poll(second["id"])["status"], "completed")

    def test_unexpected_failure_does_not_skip_cleanup_or_keep_lock(self):
        FakeAdapter.fail = FakeAdapter.release = True
        _, initial = self.request(body={"text": "erro controlado"})
        final = self.poll(initial["id"])
        self.assertEqual(final["status"], "error")
        self.assertNotIn("PRIVATE_ERROR", json.dumps(final))
        self.assertTrue(FakeAdapter.instances[0].closed)
        FakeAdapter.fail = False
        _, retry = self.request(body={"text": "recuperar"})
        self.assertEqual(self.poll(retry["id"])["status"], "completed")
