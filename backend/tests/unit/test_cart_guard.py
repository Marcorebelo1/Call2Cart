import json
import unittest
from types import SimpleNamespace

from mcp_server.middleware.cart_guard import CartBlocked, CartGuard, element_labels


CART_PAGE = """### Page
- Page URL: https://shop.example/carrinho
### Snapshot
```yaml
- button "Pesquisar" [ref=e12]
- link "Leite Vale 1 L" [ref=e20]:
  - /url: /produto/leite
- button "Diminuir quantidade de Leite Vale 1 L" [ref=e31]: −
- button "Aumentar quantidade de Leite Vale 1 L" [ref=e32]: +
- button [ref=e33]: +
- button "Remover Leite Vale 1 L" [ref=e36]: Remover
- button "Esvaziar carrinho" [ref=e40]
- link "Continuar a comprar" [ref=e41]
- spinbutton "Quantidade" [ref=e42]
```"""


def call(name, **arguments):
    return SimpleNamespace(message=SimpleNamespace(name=name, arguments=arguments))


def text(value):
    return SimpleNamespace(is_error=False, content=[SimpleNamespace(text=value)])


def page(url):
    return text(f"### Page\n- Page URL: {url}\n")


class CartGuardTests(unittest.IsolatedAsyncioTestCase):
    async def run_call(self, guard, context, result=None):
        async def tool(inner):
            return result or text("ok")
        return await guard.on_call_tool(context, tool)

    async def approve(self, guard, quantity=None, decision="approved"):
        proposal = {"shop": "x", "operation": "add", "product_name": "Leite", **({"quantity": quantity} if quantity else {})}
        await self.run_call(guard, call("cart_request_approval", proposal=proposal),
                            text(json.dumps({"approval_id": "a1", "decision": decision})))

    async def guard_on_cart_page(self):
        guard = CartGuard()
        await self.run_call(guard, call("browser_snapshot"), text(CART_PAGE))
        return guard

    def test_snapshot_names_are_read_by_reference(self):
        labels = element_labels(CART_PAGE)
        self.assertEqual(labels["e36"], ["Remover Leite Vale 1 L", "Remover"])
        self.assertEqual(labels["e33"], ["", "+"])
        # A container line never swallows the next element; attributes may sit before the inline text.
        real = element_labels('- generic [ref=e1]:\n  - button [ref=e2]: Remover\n- button "D" [ref=e3] [cursor=pointer]: −')
        self.assertEqual(real, {"e1": ["", ""], "e2": ["", "Remover"], "e3": ["D", "−"]})

    async def test_cart_controls_need_an_approval_and_other_controls_do_not(self):
        guard = await self.guard_on_cart_page()
        for ref in ("e31", "e32", "e33", "e36", "e40"):
            with self.assertRaises(CartBlocked):
                await self.run_call(guard, call("browser_click", target=ref))
        with self.assertRaises(CartBlocked):
            await self.run_call(guard, call("browser_type", target="e42", text="3"))
        with self.assertRaises(CartBlocked):  # The model's own description also counts.
            await self.run_call(guard, call("browser_click", target="e99", element="Adicionar ao carrinho"))
        for ref in ("e12", "e20", "e41"):
            await self.run_call(guard, call("browser_click", target=ref))
        await self.run_call(guard, call("browser_type", target="e12", text="leite"))

    async def test_an_approval_allows_the_clicks_of_that_operation_only(self):
        guard = await self.guard_on_cart_page()
        await self.approve(guard, quantity=2)
        for _ in range(3):  # Quantity 2 plus one extra click (a dialog or picker).
            await self.run_call(guard, call("browser_click", target="e32"), page("https://shop.example/carrinho"))
        with self.assertRaises(CartBlocked):
            await self.run_call(guard, call("browser_click", target="e32"))

    async def test_rejected_or_expired_approvals_allow_nothing(self):
        for decision in ("rejected", "expired", "cancelled"):
            guard = await self.guard_on_cart_page()
            await self.approve(guard, decision=decision)
            with self.assertRaises(CartBlocked):
                await self.run_call(guard, call("browser_click", target="e36"))

    async def test_the_window_closes_on_the_next_item(self):
        # Approval for water, water added, then the agent searches the next product: oil needs its own approval.
        guard = await self.guard_on_cart_page()
        await self.approve(guard, quantity=2)
        await self.run_call(guard, call("browser_click", target="e32"), page("https://shop.example/pesquisa?q=agua"))
        await self.run_call(guard, call("browser_click", target="e12"), page("https://shop.example/pesquisa?q=oleo"))
        with self.assertRaises(CartBlocked):
            await self.run_call(guard, call("browser_click", target="e32"))

    async def test_opening_the_product_page_after_approval_is_fine(self):
        guard = await self.guard_on_cart_page()
        await self.approve(guard)
        await self.run_call(guard, call("browser_click", target="e20"), page("https://shop.example/produto/leite"))
        await self.run_call(guard, call("browser_snapshot"),
                            text('- Page URL: https://shop.example/produto/leite\n- button "Adicionar ao carrinho" [ref=e99]'))
        await self.run_call(guard, call("browser_click", target="e99"), page("https://shop.example/produto/leite"))

    async def test_targets_must_be_references_from_the_latest_reading(self):
        guard = await self.guard_on_cart_page()
        await self.approve(guard)
        for target in ("button.remove", "#minicart", "e999"):
            with self.assertRaises(CartBlocked) as blocked:
                await self.run_call(guard, call("browser_click", target=target))
            self.assertEqual(blocked.exception.reason, "unknown_target")
            self.assertNotIn("Bloqueado", str(blocked.exception))  # Not a cart violation, just an invalid call.

    async def test_hints_count_as_part_of_the_name(self):
        guard = CartGuard()
        await self.run_call(guard, call("browser_snapshot"), text(
            "- generic [ref=e5] [cursor=pointer] [hint: minicart cart]\n"
            "- generic [ref=e6] [cursor=pointer] [hint: increase quantity]"))
        await self.run_call(guard, call("browser_click", target="e5"))  # Opening the cart changes nothing.
        with self.assertRaises(CartBlocked):
            await self.run_call(guard, call("browser_click", target="e6"))

    async def test_navigating_to_the_product_after_approval_is_fine(self):
        # Codex approves on the results page, then opens the search URL again before clicking.
        guard = await self.guard_on_cart_page()
        await self.approve(guard)
        await self.run_call(guard, call("browser_navigate", url="https://shop.example/pesquisa?q=oleo"),
                            page("https://shop.example/pesquisa?q=oleo"))
        await self.run_call(guard, call("browser_snapshot"), text(CART_PAGE))
        await self.run_call(guard, call("browser_click", target="e32"))

    async def test_a_new_proposal_closes_the_window(self):
        guard = await self.guard_on_cart_page()
        await self.approve(guard)
        await self.run_call(guard, call("cart_request_approval", proposal={"shop": "x", "operation": "clear"}), text("{}"))
        with self.assertRaises(CartBlocked):
            await self.run_call(guard, call("browser_click", target="e40"))


if __name__ == "__main__":
    unittest.main()


class RepeatedApprovalTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_repeated_proposal_is_flagged_to_the_agent(self):
        import asyncio
        from approvals import ApprovalBroker, CartProposal
        broker = ApprovalBroker()
        proposal = CartProposal(shop="x", operation="add", product_name="Água", quantity=2)
        results = []
        for _ in range(2):
            task = asyncio.create_task(broker.request(proposal))
            await asyncio.sleep(0)
            broker.decide(broker.pending.id, True)
            results.append(await task)
        self.assertEqual([result["repeats_approved"] for result in results], [False, True])
