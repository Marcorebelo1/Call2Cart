"""Replay browser observations through the real cart agent loop."""

import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch

from agent.cart import CartPlan, CartPolicy, CartRequest
from agent.orchestrator import SEARCH_TOOLS, run
from agent.session import SessionReport


HOME = "https://www.continente.pt/"
RICE = HOME + "produto/arroz.html"
MILK = HOME + "produto/leite.html"
SEARCH = HOME + "pesquisa/?q=produto"
TOOLS = [
    SimpleNamespace(name=name, description="", input_schema={"properties": {key: {}
                    for key in ("url", "target", "text", "submit")}})
    for name in sorted(SEARCH_TOOLS)
]


def snapshot(url, *, cart=None, product=None):
    lines = [
        "- Page URL: " + url,
        '- banner [ref=e1]:',
        '  - generic [ref=e2] [cursor=pointer]:',
        '    - generic [ref=e3]: "0"',
        '    - generic [ref=e4]: 0,00€',
        '  - combobox "Introduza o termo que deseja pesquisar" [ref=e5]',
    ]
    if cart is not None:
        lines += [
            '  - generic [ref=e6]:',
            '    - generic [ref=e7]:',
            '      - button "Fechar mini carrinho" [ref=e8]',
            '      - heading "O seu carrinho" [level=3]',
            f'      - text: {len(cart)} Produto(s)',
            '    - region "scrollable content":',
        ]
        for name, path, quantity, ref in cart:
            lines += [
                f'      - \'listitem "Produto: {name}, Quantidade: undefined, Preço: 1,00€"\':',
                f'        - /url: {path}',
                f'        - textbox "Insira a quantidade" [ref=e{ref}]: "{quantity}"',
                f'        - button "Aumentar quantidade" [ref=e{ref + 1}]',
                f'        - button "Reduzir quantidade" [ref=e{ref + 2}]',
                f'        - button "Remover {name} do carrinho" [ref=e{ref + 3}]',
            ]
        lines += ['    - button "Comprar produtos no carrinho" [ref=e99]']
    if product:
        lines += [
            '- main:',
            '  - generic:',
            '    - generic:',
            f'      - heading "{product}" [level=1]',
            '    - button "Adicionar ao carrinho" [ref=e9]',
        ]
    if url == SEARCH:
        lines += [
            '- Page Title: Continente Online',
            '- generic: Encontramos 2 produtos para produto',
            '- generic:',
            f'  - /url: {RICE}',
            '  - heading "Arroz" [level=2]',
            '  - text: "1,00€"',
            '  - button "Adicionar ao carrinho" [ref=e30]',
            '- generic:',
            f'  - /url: {MILK}',
            '  - heading "Leite" [level=2]',
            '  - text: "1,00€"',
            '  - button "Adicionar ao carrinho" [ref=e31]',
        ]
    return "\n".join(lines)


def action(name, arguments, observation):
    return ("browser_" + name, arguments, observation)


def read(url, **kwargs):
    return action("snapshot", {}, snapshot(url, **kwargs))


def click(url, ref):
    return action("click", {"target": f"e{ref}"}, "- Page URL: " + url)


def navigate(url):
    return action("navigate", {"url": url}, "- Page URL: " + url)


def search(text, previous_url):
    return action("type", {"target": "e5", "text": text, "submit": True}, "- Page URL: " + previous_url)


class CartAgentTests(unittest.IsolatedAsyncioTestCase):
    def test_only_the_current_product_and_quantity_can_be_changed(self):
        policy = CartPolicy(CartPlan(operations=[
            CartRequest(action="add", product="Arroz", quantity=1),
        ]))
        policy.observe("browser_navigate", "- Page URL: " + HOME)
        policy.observe("browser_snapshot", snapshot(HOME, cart=[
            ("Arroz", RICE, 1, 10), ("Leite", MILK, 1, 20),
        ]))
        with self.assertRaises(ValueError):
            policy.validate("browser_click", {"target": "e21"})
        policy.pending = policy.validate("browser_click", {"target": "e11"})
        policy.observe("browser_snapshot", snapshot(HOME, cart=[
            ("Arroz", RICE, 2, 10), ("Leite", MILK, 1, 20),
        ]))
        with self.assertRaises(ValueError):
            policy.validate("browser_click", {"target": "e11"})

    def test_cart_control_is_recognized_with_or_without_login(self):
        for header in [
            '  - link "Carrinho" [ref=e2] [cursor=pointer]:\n'
            '    - /url: https://www.continente.pt/recomendacoes/?rurl=3\n',
            '  - link "Cart 8 Items" [ref=e2] [cursor=pointer]:\n'
            '    - /url: https://www.continente.pt/recomendacoes/?rurl=3\n',
            '  - generic [ref=e1]:\n'
            '    - button "Login ou Registo" [ref=e6] [cursor=pointer]\n'
            '    - generic [ref=e2] [cursor=pointer]\n',
        ]:
            policy = CartPolicy(CartPlan(operations=[
                CartRequest(action="add", product="Arroz", quantity=1),
            ]))
            policy.observe("browser_navigate", "- Page URL: " + HOME)
            policy.observe("browser_snapshot", "- Page URL: " + HOME + "\n- banner:\n" + header
                           + '- main:\n  - heading "Supermercado"\n')
            self.assertIsNone(policy.validate("browser_click", {"target": "e2"}))
            with self.assertRaises(ValueError):
                policy.validate("browser_navigate", {"url": HOME + "recomendacoes/?rurl=3"})
        policy.observe("browser_snapshot", snapshot(HOME, cart=[("Arroz", RICE, 1, 10)])
                       .replace("[ref=e", "[ref=f3e"))
        change = policy.validate("browser_click", {"target": "f3e11"})
        self.assertEqual(change.after, 2)
        with self.assertRaises(ValueError):
            policy.validate("browser_click", {"target": "f3e99"})
        policy.pending = change
        policy.observe("browser_snapshot", snapshot(HOME).replace('generic [ref=e3]: "0"',
                                                                   'generic "Carrinho" [ref=e3]: "1"'))
        self.assertEqual(policy.verification_target(), "e2")

    async def replay(self, request, steps, plan, *, extra_calls=(), extra_at=None):
        decisions = iter(extra_calls)
        extra_at = len(steps) if extra_at is None else extra_at
        position = 0
        report = SessionReport(request, live=True)
        test = self

        class Browser:
            async def list_tools(self):
                return SimpleNamespace(tools=TOOLS)

            async def call_tool(self, name, args):
                nonlocal position
                test.assertLess(position, len(steps))
                expected_name, expected_args, observation = steps[position]
                test.assertEqual((name, args), (expected_name, expected_args))
                position += 1
                if observation is None:
                    return SimpleNamespace(content=[], is_error=True)
                return SimpleNamespace(content=[SimpleNamespace(text=observation)], is_error=False)

        @asynccontextmanager
        async def connect(**kwargs):
            yield Browser()

        def decide(_messages, tools, *, response_schema=None):
            if response_schema:
                return {"message": {"content": json.dumps({"operations": [
                    {"action": action, "product": product, "quantity": quantity}
                    for action, product, quantity in plan
                ]})}}
            message = next(decisions, None) if position == extra_at else None
            if message is None and position < len(steps):
                name, args, _ = steps[position]
                message = {"tool_calls": [{"function": {"name": name, "arguments": dict(args)}}]}
            if message is None:
                message = {"content": "Concluído."}
            for call in message.get("tool_calls", []):
                function = call["function"]
                if function["name"] != "browser_click":
                    continue
                arguments = function["arguments"]
                for tool in tools:
                    if tool["function"]["name"] == "browser_click":
                        options = tool["function"]["parameters"]["properties"]["target"]["enum"]
                        arguments["target"] = next((option for option in options
                                                    if option.endswith(f'[{arguments["target"]}]')),
                                                   arguments["target"])
            return {"message": {"role": "assistant", **message}}

        with patch("agent.orchestrator.connect", connect), patch("agent.orchestrator.chat", side_effect=decide):
            answer = await run(request, allow_cart=True, report=report)
        self.assertEqual(position, len(steps))
        return report.finish("test", "completed", answer)

    async def test_add_two_products_and_increase_one_in_the_cart(self):
        rice = ("Arroz", RICE, 1, 10)
        rice_two = ("Arroz", RICE, 2, 10)
        milk = ("Leite", MILK, 1, 20)
        summary = await self.replay("Adiciona duas unidades de arroz e uma de leite.", [
            navigate(HOME), read(HOME), search("arroz", HOME), read(SEARCH), navigate(RICE),
            read(RICE, product="Arroz"), click(RICE, 2), read(RICE, cart=[]),
            click(RICE, 8), read(RICE, product="Arroz"), click(RICE, 9),
            read(RICE, cart=[rice]), action("click", {"target": "e11"}, None), read(RICE, cart=[rice]),
            read(RICE, cart=[rice]), read(RICE, cart=[rice]), read(RICE, cart=[rice_two]),
            click(RICE, 8), read(RICE, product="Arroz"),
            search("leite", RICE), read(SEARCH), click(SEARCH, 31), read(SEARCH, cart=[rice_two, milk]),
        ], [("add", "arroz", 2), ("add", "leite", 1)])
        self.assertEqual([(item.name, item.quantity) for item in summary.cart], [("Arroz", 2), ("Leite", 1)])
        self.assertIn("Arroz · 1 → 2 un.", summary.description)

    async def test_reduce_remove_and_verify_empty_cart(self):
        rice_two = ("Arroz", RICE, 2, 10)
        rice = ("Arroz", RICE, 1, 10)
        milk = ("Leite", MILK, 1, 20)
        summary = await self.replay("Retira uma unidade de arroz e depois esvazia o carrinho.", [
            navigate(HOME), read(HOME), click(HOME, 2), read(HOME, cart=[rice_two, milk]),
            click(HOME, 12), read(HOME, cart=[rice, milk]), click(HOME, 13),
            read(HOME, cart=[milk]), click(HOME, 23), read(HOME, cart=[]),
        ], [("remove", "Arroz", 1), ("clear", "", None)])
        self.assertIn("O carrinho está vazio.", summary.description)
        self.assertIn("Arroz · 2 → 1 un.", summary.description)
        self.assertIn("Leite · 1 → 0 un.", summary.description)

    async def test_checkout_and_new_mutations_are_blocked_before_verification(self):
        rice = ("Arroz", RICE, 1, 10)
        forbidden = {"tool_calls": [{"function": {"name": "browser_click", "arguments": {"target": "e99"}}}]}
        with self.assertRaisesRegex(RuntimeError, "limite de passos"):
            await self.replay("Remove o arroz.", [
                navigate(HOME), read(HOME), click(HOME, 2), read(HOME, cart=[rice]),
                click(HOME, 13), read(HOME, cart=[rice]),
            ], [("remove", "Arroz", None)], extra_calls=[forbidden] * 64)

    async def test_recovers_after_six_rejected_calls(self):
        rice = ("Arroz", RICE, 1, 10)
        invalid = {"tool_calls": [{"function": {"name": "browser_click", "arguments": {"target": "e99"}}}]}
        summary = await self.replay("Remove o arroz.", [
            navigate(HOME), read(HOME), click(HOME, 2), read(HOME, cart=[rice]),
            click(HOME, 13), read(HOME, cart=[]),
        ], [("remove", "Arroz", None)], extra_calls=[invalid] * 6, extra_at=4)
        self.assertIn("O carrinho está vazio.", summary.description)
