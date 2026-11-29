"""Approval identity, expiry and HTTP trust boundaries; no real agent or shop."""

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from pydantic import ValidationError

from approvals import APPROVAL_SECONDS, ApprovalBroker, ApprovalConflict, CartProposal
from api.routes.agent import Job, run_job
from api.main import app, lifespan
from agents.codex.app_server import AppServer
from agents.codex.config import Settings, restricted_config


PROPOSAL = {"shop": "Loja de teste", "operation": "add", "product_name": "Leite Demo A", "quantity": 1}


class ApprovalTests(unittest.IsolatedAsyncioTestCase):
    async def pending(self, broker, proposal=None):
        task = asyncio.create_task(broker.request(CartProposal(**(proposal or PROPOSAL))))
        await asyncio.sleep(0)
        return task

    async def test_approval_is_bound_to_immutable_product_and_quantity(self):
        broker = ApprovalBroker()
        task = await self.pending(broker)
        entry = broker.pending
        with self.assertRaises(ValidationError):
            entry.proposal.quantity = 9
        broker.decide(entry.id, True)
        result = await task
        self.assertEqual(result["decision"], "approved")
        self.assertEqual(result["proposal"], CartProposal(**PROPOSAL).model_dump(mode="json"))
        with self.assertRaises(ApprovalConflict):
            broker.decide(entry.id, True)

    async def test_rejection_allows_a_later_proposal_but_not_reuse(self):
        broker = ApprovalBroker()
        first = await self.pending(broker)
        first_id = broker.pending.id
        broker.decide(first_id, False)
        self.assertEqual((await first)["decision"], "rejected")
        second = await self.pending(broker)
        self.assertNotEqual(broker.pending.id, first_id)
        with self.assertRaises(ApprovalConflict):
            broker.decide(first_id, True)
        broker.decide(broker.pending.id, True)
        self.assertEqual((await second)["decision"], "approved")

    async def test_expiry_at_exactly_300_seconds_with_simulated_clock(self):
        now = [0.0]
        broker = ApprovalBroker(clock=lambda: now[0])
        task = await self.pending(broker)
        identity = broker.pending.id
        self.assertEqual((broker.pending.expires_at - broker.pending.created_at).total_seconds(), 300)
        now[0] = 299.999
        self.assertIsNotNone(broker.pending)
        now[0] = 300
        self.assertIsNone(broker.pending)
        self.assertEqual((await task)["decision"], "expired")
        with self.assertRaises(ApprovalConflict):
            broker.decide(identity, True)

    async def test_cancellation_resolves_wait_and_refuses_late_decision(self):
        broker = ApprovalBroker()
        task = await self.pending(broker)
        identity = broker.pending.id
        broker.cancel()
        self.assertEqual((await asyncio.wait_for(task, .1))["decision"], "cancelled")
        with self.assertRaises(ApprovalConflict):
            broker.decide(identity, True)
        self.assertEqual((await broker.request(CartProposal(**PROPOSAL)))["decision"], "cancelled")

    async def test_disconnected_request_cannot_leave_approvable_state(self):
        broker = ApprovalBroker()
        task = await self.pending(broker)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertIsNone(broker.pending)
        self.assertEqual(broker.history[0].status, "cancelled")

    async def test_only_one_pending_proposal(self):
        broker = ApprovalBroker()
        task = await self.pending(broker)
        with self.assertRaises(ApprovalConflict):
            await broker.request(CartProposal(**PROPOSAL))
        broker.cancel()
        await task

    def test_proposal_does_not_accept_session_id_or_invent_optional_fields(self):
        proposal = CartProposal(**PROPOSAL)
        self.assertIsNone(proposal.total_price)
        self.assertIsNone(proposal.package)
        with self.assertRaises(ValidationError):
            CartProposal(**PROPOSAL, session_id="chosen-by-model")
        for url in ["https://example.com/p?access_token=fixture", "https://example.com/p?code=fixture",
                    "https://example.com/p?session_id=fixture", "https://example.com/p?cookie=fixture",
                    "https://example.com:invalid/p", "https://example.com/p with spaces"]:
            with self.subTest(url=url), self.assertRaises(ValidationError):
                CartProposal(**PROPOSAL, product_url=url)
        with self.assertRaises(ValidationError):
            CartProposal(shop="x", operation="add", product_name="x")
        with self.assertRaises(ValidationError):
            CartProposal(shop="x", operation="remove", product_name="x", quantity=0)

    def test_differentiated_timeouts_and_secret_only_in_process_configuration(self):
        config = restricted_config(Path("output"), Settings(), {}, approval_env={"CALL2CART_APPROVAL_TOKEN": "private-fixture"})
        server = config["mcp_servers.call2cart"]
        self.assertEqual(server["tool_timeout_sec"], 330)
        self.assertIn("90", server["args"])
        self.assertNotIn("private-fixture", json.dumps(server["args"]))
        self.assertEqual(server["env"]["CALL2CART_APPROVAL_TOKEN"], "private-fixture")

    async def test_waiting_for_human_does_not_consume_execution_budget(self):
        from tests.unit.test_codex_api import FakeAdapter
        job = Job("fixture")
        class Adapter(FakeAdapter):
            async def execute(self, text):
                result = await job.approvals.request(CartProposal(**PROPOSAL))
                self.callback("item/completed", {"item": {"id": "reply", "type": "agentMessage", "phase": "final_answer", "text": result["decision"]}})
                return "completed"
        lock = asyncio.Lock()
        await lock.acquire()
        with tempfile.TemporaryDirectory() as root, patch("api.routes.agent.AppServer", Adapter), patch("api.routes.agent.LOG_ROOT", Path(root)):
            work = asyncio.create_task(run_job(job, lock, Settings(task_timeout=.05)))
            while job.approvals.pending is None:
                await asyncio.sleep(.001)
            await asyncio.sleep(.15)
            self.assertEqual(job.status, "waiting_approval")
            self.assertFalse(work.done())
            job.approvals.decide(job.approvals.pending.id, True)
            await work
        self.assertEqual(job.status, "completed")
        self.assertFalse(lock.locked())

    async def test_navigation_keeps_its_short_limit_while_approval_can_wait(self):
        from mcp_server.server import Metrics
        async def delayed(context):
            await asyncio.sleep(.04)
            return SimpleNamespace(is_error=False)
        with tempfile.TemporaryDirectory() as root:
            metrics = Metrics(Path(root) / "metrics.jsonl", navigation_timeout=.01)
            context = SimpleNamespace(message=SimpleNamespace(name="browser_wait_for", arguments={}))
            with self.assertRaises(TimeoutError):
                await metrics.on_call_tool(context, delayed)
            context.message.name = "cart_request_approval"
            result = await metrics.on_call_tool(context, delayed)
            self.assertFalse(result.is_error)

    async def test_simultaneous_completion_cannot_override_requested_cancellation(self):
        from tests.unit.test_codex_api import FakeAdapter
        job = Job("fixture")
        class Adapter(FakeAdapter):
            async def execute(self, text):
                self.callback("item/completed", {"item": {"id": "reply", "type": "agentMessage", "phase": "final_answer", "text": "Concluído."}})
                job.cancel.set()
                return "completed"
        lock = asyncio.Lock()
        await lock.acquire()
        with tempfile.TemporaryDirectory() as root, patch("api.routes.agent.AppServer", Adapter), patch("api.routes.agent.LOG_ROOT", Path(root)):
            await run_job(job, lock, Settings())
        self.assertEqual(job.status, "cancelled")
        self.assertFalse(lock.locked())

    async def test_native_error_diagnostic_keeps_category_without_raw_message(self):
        import sys
        job = Job("fixture")
        lock = asyncio.Lock()
        await lock.acquire()
        with tempfile.TemporaryDirectory() as root:
            client = AppServer(Settings(), Path(root), job.event,
                               command=[sys.executable, str(Path(__file__).parents[1] / "support" / "fake_codex.py"), "turn_error"])
            with patch("api.routes.agent.AppServer", return_value=client), patch("api.routes.agent.LOG_ROOT", Path(root)):
                await run_job(job, lock, Settings())
        self.assertEqual(job.status, "error")
        self.assertEqual(job.metrics["turn_error_kind"], "other")
        self.assertNotIn("SECRET_ERROR", json.dumps(job.metrics) + job.progress().model_dump_json())


class ApprovalHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.env = patch.dict(os.environ, {"CALL2CART_API_TOKEN": "client-fixture"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.life = lifespan(app)
        await self.life.__aenter__()
        self.job = Job("fixture")
        app.state.codex_jobs[self.job.id] = self.job
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 4000)), base_url="http://local")
        self.internal = f"/_internal/cart/{self.job.id}/request"
        self.private_headers = {"Authorization": "Bearer " + self.job.approval_secret}
        self.public_headers = {"Authorization": "Bearer client-fixture"}

    async def asyncTearDown(self):
        self.job.approvals.cancel()
        await self.client.aclose()
        await self.life.__aexit__(None, None, None)

    async def wait_request(self):
        task = asyncio.create_task(self.client.post(self.internal, headers=self.private_headers, json=PROPOSAL))
        while self.job.approvals.pending is None:
            await asyncio.sleep(.001)
        return task, self.job.approvals.pending.id

    async def test_pending_query_and_authenticated_decision_no_secret_leak(self):
        task, identity = await self.wait_request()
        response = await self.client.get(f"/agent/codex/sessions/{self.job.id}", headers=self.public_headers)
        self.assertEqual(response.json()["status"], "waiting_approval")
        self.assertEqual(response.json()["pending_approval"]["id"], identity)
        self.assertNotIn(self.job.approval_secret, response.text)
        path = f"/agent/codex/sessions/{self.job.id}/approvals/{identity}/decision"
        self.assertEqual((await self.client.post(path, json={"approved": True})).status_code, 401)
        self.assertEqual((await self.client.post(path, headers=self.public_headers, json={"approved": "true"})).status_code, 422)
        self.assertEqual((await self.client.post(path, headers=self.public_headers, json={"approved": True})).status_code, 200)
        self.assertEqual((await task).json()["decision"], "approved")
        self.assertEqual((await self.client.post(path, headers=self.public_headers, json={"approved": True})).status_code, 409)

    async def test_other_session_and_unknown_proposal_cannot_be_decided(self):
        task, identity = await self.wait_request()
        other = Job("other")
        app.state.codex_jobs[other.id] = other
        path = f"/agent/codex/sessions/{other.id}/approvals/{identity}/decision"
        self.assertEqual((await self.client.post(path, headers=self.public_headers, json={"approved": True})).status_code, 409)
        path = f"/agent/codex/sessions/{self.job.id}/approvals/missing/decision"
        self.assertEqual((await self.client.post(path, headers=self.public_headers, json={"approved": True})).status_code, 409)
        self.job.approvals.cancel()
        await task

    async def test_internal_route_rejects_client_token_other_run_and_public_peers(self):
        self.assertEqual((await self.client.post(self.internal, json=PROPOSAL)).status_code, 404)
        self.assertEqual((await self.client.post(self.internal, headers=self.public_headers, json=PROPOSAL)).status_code, 404)
        self.assertEqual((await self.client.post(self.internal, headers={"Authorization": self.job.approval_secret}, json=PROPOSAL)).status_code, 404)
        self.assertEqual((await self.client.post(self.internal, headers={**self.private_headers, "X-Forwarded-For": "127.0.0.1"}, json=PROPOSAL)).status_code, 404)
        other = Job("other")
        app.state.codex_jobs[other.id] = other
        self.assertEqual((await self.client.post(f"/_internal/cart/{other.id}/request", headers=self.private_headers, json=PROPOSAL)).status_code, 404)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("198.51.100.1", 1)), base_url="http://local") as remote:
            self.assertEqual((await remote.post(self.internal, headers=self.private_headers, json=PROPOSAL)).status_code, 404)
        self.assertFalse(any("/_internal" in path for path in app.openapi()["paths"]))

    async def test_cancel_resolves_http_wait_and_rejects_late_decision(self):
        task, identity = await self.wait_request()
        response = await self.client.post(f"/agent/codex/sessions/{self.job.id}/cancel", headers=self.public_headers)
        self.assertEqual(response.json()["status"], "cancelling")
        self.assertEqual((await asyncio.wait_for(task, .1)).json()["decision"], "cancelled")
        path = f"/agent/codex/sessions/{self.job.id}/approvals/{identity}/decision"
        self.assertEqual((await self.client.post(path, headers=self.public_headers, json={"approved": True})).status_code, 409)

    async def test_expired_http_decision_is_rejected(self):
        task, identity = await self.wait_request()
        self.job.approvals.clock = lambda: self.job.approvals.deadline
        path = f"/agent/codex/sessions/{self.job.id}/approvals/{identity}/decision"
        self.assertEqual((await self.client.post(path, headers=self.public_headers, json={"approved": True})).status_code, 409)
        self.assertEqual((await task).json()["decision"], "expired")
