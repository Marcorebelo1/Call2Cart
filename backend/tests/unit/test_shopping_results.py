"""Structured results: observed links, explicit verification and approval identity."""

import asyncio
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from agents.settings import Settings
from agents.results import ObservedLinks, ShoppingResult, decode_result, public_product_url, result_lists
from sessions.run import Job, run_job
from agents.codex.events import CodexEvents
from approvals import Approval, CartProposal
from tests.unit.test_codex_api import FakeAdapter


URL = "https://shop.example/product/a"


def proposal(operation="add", quantity=1):
    return CartProposal(shop="Loja de teste", operation=operation,
                        product_name=None if operation == "clear" else "Leite observado",
                        quantity=quantity, product_url=None if operation == "clear" else URL)


def entry(operation="add", quantity=1, status="approved", identity="approval-a"):
    now = datetime.now(timezone.utc)
    return Approval(id=identity, proposal=proposal(operation, quantity), status=status,
                    created_at=now, expires_at=now + timedelta(seconds=300))


def output(identity="approval-a", quantity_after=1, verified=True):
    return ShoppingResult(answer="Resultado observado.", products=[{"name": "Leite observado", "url": URL}],
                          cart_changes=[{"approval_id": identity, "verified": verified,
                                         "quantity_after": quantity_after, "product_url": URL}])


CART = "https://shop.example/carrinho"


def calls():
    return [{"id": "s0", "tool": "browser_snapshot", "status": "completed", "started_ms": 5, "finished_ms": 8},
            {"id": "c1", "tool": "browser_click", "status": "completed", "started_ms": 20, "finished_ms": 30},
            {"id": "s1", "tool": "browser_snapshot", "status": "completed", "started_ms": 40, "finished_ms": 50}]


def readings(after="- leite observado · quantidade 1", before="- leite observado · quantidade 2"):
    """Casefolded page texts: the cart before the click (s0) and after it (s1)."""
    return {"s0": f"page url: {CART}\n{before}", "s1": f"page url: {CART}\n{after}"}


EMPTY = readings(after="o seu carrinho está vazio")
GONE = readings(after="- água serra · quantidade 2")


class ShoppingResultTests(unittest.TestCase):
    def setUp(self):
        self.links = ObservedLinks()
        self.links.collect({"content": [{"type": "text", "text": "Page URL: https://shop.example/\n- link Leite\n  - /url: /product/a"}]})
        self.windows = {"approval-a": {"approved": 10, "end": 60}}

    def test_explicit_json_schema_and_human_answer_without_text_scraping(self):
        result = decode_result(output().model_dump_json())
        self.assertEqual(result.answer, "Resultado observado.")
        self.assertIsNone(decode_result("Resposta de um adaptador anterior."))
        schema = ShoppingResult.model_json_schema()
        self.assertEqual(schema["properties"]["products"]["maxItems"], 5)
        self.assertEqual(set(schema["required"]), {"answer", "products", "cart_changes"})
        with self.assertRaises(ValueError):
            decode_result('{"answer":"faltam listas"}')

    def test_links_are_observed_generic_relative_urls_without_secret_urls(self):
        self.assertEqual(self.links.known(URL), URL)
        self.assertIsNone(self.links.known("https://shop.example/product/invented"))
        for url in ["javascript:alert(1)", "file:///private", "https://user:password@shop.example/p",
                    "https://shop.example/p?access_token=secret", "https://shop.example/p?session_id=private"]:
            self.assertIsNone(public_product_url(url))

    def test_found_products_deduplicate_and_omit_unobserved_links(self):
        payload = output().model_dump()
        payload["products"] += [payload["products"][0], {"name": "Inventado", "url": "https://shop.example/other"}]
        result = ShoppingResult.model_validate(payload)
        products, _ = result_lists(result, [], self.links, {}, [])
        self.assertEqual([(p.name, p.url) for p in products], [("Leite observado", URL)])

    def test_add_uses_approved_product_and_quantity_with_post_action_observation(self):
        products, changes = result_lists(output(quantity_after=3), [entry(quantity=2)], self.links, self.windows, calls(), readings())
        self.assertEqual(len(products), 1)
        self.assertEqual((changes[0].name, changes[0].quantity, changes[0].quantity_after, changes[0].url),
                         ("Leite observado", 2, 3, URL))

    def test_approval_alone_rejection_expiration_and_uncertainty_never_become_success(self):
        for status in ["rejected", "expired", "cancelled", "pending"]:
            self.assertEqual(result_lists(output(), [entry(status=status)], self.links, self.windows, calls(), readings())[1], [])
        self.assertEqual(result_lists(output(verified=False), [entry()], self.links, self.windows, calls(), readings())[1], [])
        self.assertEqual(result_lists(output(), [entry()], self.links, self.windows, [])[1], [])
        self.assertEqual(result_lists(output(), [entry()], self.links, {}, calls())[1], [])

    def test_snapshot_before_mutation_or_after_next_proposal_is_not_confirmation(self):
        self.assertEqual(result_lists(output(), [entry()], self.links, self.windows, calls()[::-1][:1], readings())[1], [])
        self.assertEqual(result_lists(output(), [entry()], self.links, {"approval-a": {"approved": 10, "end": 35}}, calls(), readings())[1], [])
        before = [dict(calls()[1]), {**calls()[2], "started_ms": 15, "finished_ms": 16}]
        self.assertEqual(result_lists(output(), [entry()], self.links, self.windows, before, readings())[1], [])

    def test_remove_quantity_change_and_clear_are_distinct_verified_operations(self):
        for operation, quantity, after in [("remove", None, 0), ("remove", 1, 2), ("set_quantity", 3, 3), ("clear", None, 0)]:
            seen = EMPTY if operation == "clear" else GONE if (operation, quantity) == ("remove", None) else readings()
            changes = result_lists(output(quantity_after=after), [entry(operation, quantity)], self.links, self.windows, calls(), seen)[1]
            self.assertEqual(changes[0].operation, operation)
            if operation == "clear":
                self.assertIsNone(changes[0].name)
                self.assertIsNone(changes[0].url)
        for operation, quantity in [("remove", None), ("set_quantity", 3), ("clear", None)]:
            self.assertEqual(result_lists(output(quantity_after=2), [entry(operation, quantity)], self.links, self.windows, calls(), readings())[1], [])

    def test_the_agent_claim_needs_the_page_to_show_the_change(self):
        def changes(operation, quantity, after, seen):
            return result_lists(output(quantity_after=after), [entry(operation, quantity)], self.links, self.windows, calls(), seen)[1]
        # Reading a page that never shows the product or an empty cart confirms nothing.
        home = {"s0": f"page url: {CART}\n- leite observado", "s1": "page url: https://shop.example/\n- promoções"}
        self.assertEqual(changes("add", 1, 1, home), [])
        self.assertEqual(changes("clear", None, 0, home), [])
        self.assertEqual(changes("remove", None, 0, home), [])  # Product missing, but on another page.
        self.assertEqual(changes("remove", None, 0, readings()), [])  # Product still on the cart page.
        self.assertEqual(changes("add", 1, 1, {}), [])
        self.assertEqual(len(changes("clear", None, 0, EMPTY)), 1)
        self.assertEqual(len(changes("remove", None, 0, GONE)), 1)
        self.assertEqual(len(changes("remove", 1, 0, GONE)), 1)  # Removing 1 of 1 empties the line.
        self.assertEqual(changes("remove", 1, 0, home), [])

    def test_unknown_or_duplicated_approval_cannot_be_reused(self):
        self.assertEqual(result_lists(output(identity="other"), [entry()], self.links, self.windows, calls(), readings())[1], [])
        result = output()
        result.cart_changes.append(result.cart_changes[0])
        self.assertEqual(len(result_lists(result, [entry()], self.links, self.windows, calls(), readings())[1]), 1)


class ShoppingResultIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_api_summary_contains_links_and_confirmed_change_not_raw_json(self):
        job = Job("Adiciona leite.")
        job.codex = CodexEvents(job)
        clock = [0]
        job.report.elapsed_ms = lambda: clock[0]

        def tool(identity, name, start, end, text=""):
            item = {"id": identity, "type": "mcpToolCall", "server": "call2cart", "tool": name}
            clock[0] = start
            job.codex("item/started", {"item": {**item, "status": "inProgress"}})
            clock[0] = end
            job.codex("item/completed", {"item": {**item, "status": "completed", "result": {"content": [{"type": "text", "text": text}]}}})

        class Adapter(FakeAdapter):
            async def execute(self, text):
                tool("navigation", "browser_navigate", 0, 1, "Page URL: https://shop.example/\n- /url: /product/a")
                pending = asyncio.create_task(job.approvals.request(proposal()))
                await asyncio.sleep(0)
                identity = job.approvals.pending.id
                clock[0] = 10
                job.approvals.decide(identity, True)
                await pending
                tool("action", "browser_click", 20, 30)
                tool("observation", "browser_snapshot", 40, 50, "Leite observado: quantidade 1")
                self.callback("item/completed", {"item": {"id": "answer", "type": "agentMessage", "phase": "final_answer",
                                                            "text": output(identity=identity).model_dump_json()}})
                return "completed"

        lock = asyncio.Lock()
        await lock.acquire()
        with tempfile.TemporaryDirectory() as root, patch("agents.codex.agent.AppServer", Adapter), patch("sessions.run.LOG_ROOT", Path(root)):
            await run_job(job, lock, Settings())
        self.assertEqual(job.result.description, "Resultado observado.")
        self.assertEqual(job.result.products[0].url, URL)
        self.assertEqual(job.result.cart_changes[0].operation, "add")
        self.assertEqual(job.result.cart_changes[0].quantity_after, 1)
        self.assertNotIn("Page URL", job.result.model_dump_json())
        self.assertFalse(lock.locked())
