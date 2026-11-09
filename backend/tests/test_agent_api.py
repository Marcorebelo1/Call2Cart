"""Contrato HTTP e exclusão de pedidos concorrentes, com o agente simulado."""

import asyncio
import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from api.main import app
from tests.http_server import local_server


class AgentApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = local_server(app)
        cls.base_url = cls.server.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.server.__exit__(None, None, None)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.token = "token-apenas-para-testes"
        self.env = patch.dict(os.environ, {"CALL2CART_API_TOKEN": self.token})
        self.env.start()
        self.addCleanup(self.env.stop)
        # Os artefactos destes testes ficam numa pasta temporária.
        self.paths = patch("agent.artifacts.__file__", str(Path(self.temporary.name) / "agent" / "artifacts.py"))
        self.paths.start()
        self.addCleanup(self.paths.stop)
        self.runner = AsyncMock(return_value="Resposta simulada.")
        self.mock_run = patch("api.agent.run", self.runner)
        self.mock_run.start()
        self.addCleanup(self.mock_run.stop)

    def request(self, payload=None, *, path="/agent/query", token=True):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + self.token
        data = json.dumps(payload).encode() if payload is not None else None
        request = Request(self.base_url + path, data=data, headers=headers)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    def test_success_passes_text_and_creates_artifacts(self):
        async def completed_agent(*args, report, **kwargs):
            report.add_activity("Vou consultar os resultados.")
            return "Resposta simulada."

        self.runner.side_effect = completed_agent
        status, body = self.request({"text": "  Procura arroz.  "})
        self.assertEqual(status, 200)
        self.assertEqual(body["answer"], "Resposta simulada.")
        self.assertEqual(body["status"], "completed")
        self.assertEqual(self.runner.call_args.args, ("Procura arroz.",))
        self.assertTrue(self.runner.call_args.kwargs["search"])
        run_dir = self.runner.call_args.kwargs["artifacts_dir"]
        self.assertEqual(run_dir.name, body["run_id"])
        session = body["session"]
        self.assertEqual(session["id"], body["run_id"])
        self.assertEqual(session["status"], "completed")
        self.assertEqual(session["request"], "Procura arroz.")
        self.assertEqual(session["description"], body["answer"])
        self.assertEqual(session["cart"], [])
        operation, = session["operations"]
        self.assertEqual(operation["description"], "Vou consultar os resultados.")
        self.assertLessEqual(0, operation["elapsed_ms"])
        self.assertLessEqual(operation["elapsed_ms"], session["duration_ms"])
        metadata = (run_dir / "debug" / "run.json").read_text(encoding="utf-8")
        self.assertEqual(json.loads(metadata)["status"], "success")
        self.assertNotIn(self.token, metadata)

    def test_read_mode(self):
        self.assertEqual(self.request({"text": "Lê a página.", "mode": "read"})[0], 200)
        self.assertFalse(self.runner.call_args.kwargs["search"])

    def test_cart_mode_uses_the_existing_query_route(self):
        status, _ = self.request({"text": "Adiciona arroz ao carrinho.", "mode": "cart"})
        self.assertEqual(status, 200)
        self.assertTrue(self.runner.call_args.kwargs["allow_cart"])

    def test_authorization(self):
        self.assertEqual(self.request({"text": "teste"}, token=False)[0], 401)
        self.token = "token-incorreto"
        self.assertEqual(self.request({"text": "teste"})[0], 401)
        self.runner.assert_not_called()

    def test_unconfigured_service(self):
        os.environ.pop("CALL2CART_API_TOKEN", None)
        self.assertEqual(self.request({"text": "teste"})[0], 503)
        self.runner.assert_not_called()

    def test_invalid_requests_never_start_the_agent(self):
        for payload in [{}, {"text": ""}, {"text": "   "}, {"text": "x" * 501},
                        {"text": 123}, {"text": "teste", "mode": "checkout"},
                        {"text": "teste", "extra": True}]:
            with self.subTest(payload=payload):
                self.assertEqual(self.request(payload)[0], 422)
        self.runner.assert_not_called()

    def test_failure_is_private_and_releases_lock(self):
        self.runner.side_effect = RuntimeError("detalhe interno para o log")
        status, body = self.request({"text": "teste"})
        self.assertEqual(status, 502)
        self.assertEqual(body["detail"]["code"], "agent_failed")
        self.assertNotIn("detalhe interno", json.dumps(body))
        self.assertIsNotNone(body["detail"]["run_id"])
        self.assertEqual(body["detail"]["session"]["status"], "error")
        self.assertEqual(body["detail"]["session"]["id"], body["detail"]["run_id"])
        self.runner.side_effect = None
        self.assertEqual(self.request({"text": "outra tentativa"})[0], 200)

    def test_nested_timeout(self):
        for error in [ExceptionGroup("MCP", [TimeoutError("timeout")]), URLError(TimeoutError("timeout"))]:
            with self.subTest(error=type(error).__name__):
                self.runner.side_effect = error
                status, body = self.request({"text": "teste"})
                self.assertEqual(status, 504)
                self.assertEqual(body["detail"]["code"], "agent_timeout")

    def test_busy_request_is_rejected_and_health_remains_available(self):
        started, release = threading.Event(), threading.Event()

        async def waiting_agent(*args, **kwargs):
            started.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
            return "Concluído."

        self.runner.side_effect = waiting_agent
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(self.request, {"text": "primeiro"})
            try:
                self.assertTrue(started.wait(timeout=2))
                status, body = self.request({"text": "segundo"})
                self.assertEqual(status, 409)
                self.assertEqual(body["detail"]["code"], "agent_busy")
                self.assertEqual(self.request(path="/health", token=False), (200, {"status": "ok"}))
            finally:
                release.set()
            self.assertEqual(first.result(timeout=3)[0], 200)

    def test_openapi_documents_endpoint_and_bearer(self):
        status, body = self.request(path="/openapi.json", token=False)
        self.assertEqual(status, 200)
        self.assertIn("/agent/query", body["paths"])
        self.assertIn("HTTPBearer", body["components"]["securitySchemes"])

    def test_live_session_exposes_activity_before_completion_and_keeps_it_on_failure(self):
        started, release = threading.Event(), threading.Event()

        async def waiting_agent(*args, report, **kwargs):
            report.add_activity("Abri o Continente.")
            started.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
            raise RuntimeError("Falha interna.")

        self.runner.side_effect = waiting_agent
        try:
            status, body = self.request({"text": "Procura arroz."}, path="/agent/sessions")
            self.assertEqual(status, 202)
            self.assertEqual(body["status"], "running")
            path = f"/agent/sessions/{body['id']}"
            self.assertTrue(started.wait(timeout=2))
            self.assertEqual(self.request(path=path, token=False)[0], 401)
            _, progress = self.request(path=path)
            self.assertEqual(progress["status"], "running")
            self.assertEqual(progress["operations"][0]["description"], "Abri o Continente.")
            self.assertEqual(self.request({"text": "Outro pedido."})[0], 409)
            self.assertEqual(self.request({"text": "Outro pedido."}, path="/agent/sessions")[0], 409)
        finally:
            release.set()

        for _ in range(20):
            status, final = self.request(path=path)
            if final["status"] != "running":
                break
            threading.Event().wait(0.02)
        self.assertEqual(status, 200)
        self.assertEqual(final["status"], "error")
        self.assertEqual(final["session"]["id"], body["id"])
        self.assertEqual(final["session"]["operations"], progress["operations"])
        self.assertGreaterEqual(final["session"]["duration_ms"], progress["operations"][0]["elapsed_ms"])
        self.assertNotIn("Falha interna.", json.dumps(final))

    def test_cancel_waits_for_cleanup_and_keeps_activity(self):
        started, cleaning, release = threading.Event(), threading.Event(), threading.Event()

        async def waiting_agent(*args, report, **kwargs):
            report.add_activity("Abri o Continente.")
            started.set()
            try:
                await asyncio.Future()
            finally:
                cleaning.set()
                while not release.is_set():
                    await asyncio.sleep(0.01)

        self.runner.side_effect = waiting_agent
        _, body = self.request({"text": "Procura arroz."}, path="/agent/sessions")
        path = f"/agent/sessions/{body['id']}"
        try:
            self.assertTrue(started.wait(timeout=2))
            self.assertEqual(self.request({}, path=path + "/cancel", token=False)[0], 401)
            status, progress = self.request({}, path=path + "/cancel")
            self.assertEqual(status, 200)
            self.assertEqual(progress["status"], "cancelling")
            self.assertTrue(cleaning.wait(timeout=2))
            self.assertEqual(self.request({}, path=path + "/cancel")[1]["status"], "cancelling")
            self.assertEqual(self.request({"text": "Outro pedido."}, path="/agent/sessions")[0], 409)
        finally:
            release.set()

        for _ in range(20):
            _, final = self.request(path=path)
            if final["status"] == "cancelled":
                break
            threading.Event().wait(0.02)
        self.assertEqual(final["status"], "cancelled")
        self.assertEqual(final["session"]["operations"], progress["operations"])
        self.assertEqual(self.request({}, path=path + "/cancel")[1], final)
        self.runner.side_effect = None
        self.assertEqual(self.request({"text": "Outro pedido."})[0], 200)


if __name__ == "__main__":
    unittest.main()
