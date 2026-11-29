import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from mcp_server.middleware.checkout_guard import CheckoutBlocked, CheckoutGuard, is_checkout_url
from mcp_server.middleware.tool_metrics import Metrics


def call(name, **arguments):
    return SimpleNamespace(message=SimpleNamespace(name=name, arguments=arguments))


def page(url):
    return SimpleNamespace(is_error=False, content=[SimpleNamespace(text=f"### Page\n- Page URL: {url}\n")])


class CheckoutGuardTests(unittest.IsolatedAsyncioTestCase):
    def test_checkout_urls_but_not_cart_urls(self):
        self.assertTrue(is_checkout_url("https://shop.example/checkout/pagamento"))
        self.assertTrue(is_checkout_url("https://shop.example/finalizar-compra"))
        self.assertFalse(is_checkout_url("https://shop.example/checkout/carrinho/"))
        self.assertFalse(is_checkout_url("https://shop.example/pesquisa?q=agua"))

    async def test_blocks_navigation_and_checkout_clicks_before_they_run(self):
        guard, ran = CheckoutGuard(), []

        async def tool(context):
            ran.append(context.message.name)
            return page("https://shop.example/carrinho")

        for context in (call("browser_navigate", url="https://shop.example/checkout"),
                        call("browser_click", element="Finalizar compra", target="e7"),
                        call("browser_click", element="Pagar agora", target="e8")):
            with self.assertRaises(CheckoutBlocked):
                await guard.on_call_tool(context, tool)
        await guard.on_call_tool(call("browser_click", element="Adicionar ao carrinho", target="e3"), tool)
        self.assertEqual(ran, ["browser_click"])

    async def test_on_a_checkout_page_only_leaving_is_allowed(self):
        guard = CheckoutGuard()

        async def opened_checkout(context):
            return page("https://shop.example/checkout/pagamento")

        async def back(context):
            return page("https://shop.example/carrinho")

        await guard.on_call_tool(call("browser_click", element="Continuar", target="e1"), opened_checkout)
        with self.assertRaises(CheckoutBlocked):
            await guard.on_call_tool(call("browser_click", element="Continuar", target="e2"), opened_checkout)
        await guard.on_call_tool(call("browser_navigate_back"), back)
        await guard.on_call_tool(call("browser_click", element="Remover leite", target="e3"), back)

    async def test_metrics_record_blocked_calls_and_result_sizes(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "metrics.jsonl"
            metrics, guard = Metrics(path), CheckoutGuard()

            async def through_guard(context):
                async def tool(inner):
                    return page("https://shop.example/")
                return await guard.on_call_tool(context, tool)

            await metrics.on_call_tool(call("browser_snapshot"), through_guard)
            with self.assertRaises(CheckoutBlocked):
                await metrics.on_call_tool(call("browser_click", element="Checkout", target="e9"), through_guard)
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        tools = [row for row in rows if row["event"] == "tool"]
        self.assertEqual([row["status"] for row in tools], ["ok", "blocked"])
        self.assertGreater(tools[0]["result_chars"], 0)
        self.assertEqual([row["reason"] for row in rows if row["event"] == "guardrail"], ["element"])


if __name__ == "__main__":
    unittest.main()
