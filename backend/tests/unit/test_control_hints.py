import json
import unittest
from types import SimpleNamespace

from mcp_server.middleware.cart_guard import CartBlocked, CartGuard
from mcp_server.middleware.control_hints import MAX_HINTS, ControlHints, header_refs, hint_words, with_hints


SNAPSHOT = """### Page
- Page URL: https://shop.example/
### Snapshot
```yaml
- banner [ref=e3]:
  - button "My Account" [ref=e59] [cursor=pointer]:
    - generic [ref=e65]: Olá
  - generic [ref=e67] [cursor=pointer]
  - button [ref=e70] [cursor=pointer]:
    - img [ref=e71]
  - link [ref=e80] [cursor=pointer]:
    - /url: /promo
  - button "Pesquisar" [ref=e82] [cursor=pointer]
- main [ref=e90]:
  - button [ref=e91] [cursor=pointer]
```"""


def evaluate_result(words):
    return SimpleNamespace(content=[SimpleNamespace(text=f"### Result\n{json.dumps(words)}\n### Ran Playwright code\n```js\n```")])


class FakeBrowser:
    def __init__(self, words_by_ref):
        self.words_by_ref, self.calls = words_by_ref, []

    async def call_tool(self, name, arguments, raise_on_error=True):
        self.calls.append((name, arguments["target"]))
        return evaluate_result(self.words_by_ref.get(arguments["target"], []))


def call(name, **arguments):
    return SimpleNamespace(message=SimpleNamespace(name=name, arguments=arguments))


async def run(middleware, name, text, **arguments):
    async def tool(context):
        return SimpleNamespace(content=[SimpleNamespace(text=text)])
    result = await middleware.on_call_tool(call(name, **arguments), tool)
    return result.content[0].text


class ControlHintsTests(unittest.IsolatedAsyncioTestCase):
    def test_words_drop_layout_noise_and_repeats(self):
        words = ["minicart", "col", "minicart", "svg", "inline", "icon", "cart", "d", "flex", "Cart"]
        self.assertEqual(hint_words(words), "minicart cart")

    def test_only_unnamed_header_controls_that_are_not_links(self):
        self.assertEqual(header_refs(SNAPSHOT), ["e67", "e70"])
        nested = "- generic [ref=e1]:\n  - navigation [ref=e2]:\n    - button [ref=e5] [cursor=pointer]\n  - button [ref=e6] [cursor=pointer]"
        self.assertEqual(header_refs(nested), ["e5"])

    def test_hints_go_next_to_the_same_reference(self):
        text = with_hints(SNAPSHOT, {"e67": "minicart cart", "e70": "wishlist"})
        self.assertIn("  - generic [ref=e67] [cursor=pointer] [hint: minicart cart]\n", text)
        self.assertIn("  - button [ref=e70] [cursor=pointer] [hint: wishlist]:\n", text)
        self.assertIn('  - button "Pesquisar" [ref=e82] [cursor=pointer]\n', text)

    async def test_snapshots_get_header_hints_from_the_page(self):
        browser = FakeBrowser({"e67": ["minicart", "col", "minicart", "icon", "cart"]})
        text = await run(ControlHints(browser), "browser_snapshot", SNAPSHOT)
        self.assertEqual(browser.calls, [("browser_evaluate", "e67"), ("browser_evaluate", "e70")])
        self.assertIn("[ref=e67] [cursor=pointer] [hint: minicart cart]", text)
        self.assertIn("  - button [ref=e70] [cursor=pointer]:", text)  # No words, no hint.
        self.assertIn("  - button [ref=e91] [cursor=pointer]\n", text)  # Outside the header.

    async def test_other_tools_and_failures_leave_the_result_alone(self):
        browser = FakeBrowser({})
        self.assertEqual(await run(ControlHints(browser), "browser_click", SNAPSHOT), SNAPSHOT)
        self.assertEqual(browser.calls, [])

        class Broken:
            async def call_tool(self, *args, **kwargs):
                raise RuntimeError("closed")
        self.assertEqual(await run(ControlHints(Broken()), "browser_snapshot", SNAPSHOT), SNAPSHOT)

    async def test_large_headers_are_capped(self):
        page = "- banner [ref=e1]:\n" + "\n".join(f"  - button [ref=e{n}] [cursor=pointer]" for n in range(2, MAX_HINTS + 30))
        browser = FakeBrowser({})
        await run(ControlHints(browser), "browser_snapshot", page)
        self.assertEqual(len(browser.calls), MAX_HINTS)


class CartGuardReadsUnnamedControlsTests(unittest.IsolatedAsyncioTestCase):
    async def test_an_unnamed_add_icon_needs_approval_and_a_plain_icon_does_not(self):
        browser = FakeBrowser({"e91": ["auc", "circle", "add", "cart"], "e70": ["wishlist", "heart"]})
        guard = CartGuard(browser)
        await run(guard, "browser_snapshot", SNAPSHOT)
        with self.assertRaises(CartBlocked):
            await run(guard, "browser_click", "ok", target="e91")
        await run(guard, "browser_click", "ok", target="e70")
        self.assertEqual(browser.calls, [("browser_evaluate", "e91"), ("browser_evaluate", "e70")])

    async def test_named_controls_are_not_read_again(self):
        browser = FakeBrowser({})
        guard = CartGuard(browser)
        await run(guard, "browser_snapshot", SNAPSHOT)
        await run(guard, "browser_click", "ok", target="e82")
        self.assertEqual(browser.calls, [])


if __name__ == "__main__":
    unittest.main()
