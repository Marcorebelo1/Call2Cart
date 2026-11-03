import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from agent.orchestrator import SEARCH_TOOLS, run
from agent.session import SessionReport, read_final_answer


class AgentSessionTests(unittest.TestCase):
    def test_final_answer_does_not_rewrite_live_activity(self):
        report = SessionReport("Procura arroz.", live=True)
        report.add_activity("Abri o Continente.")
        read_final_answer('{"answer":"Feito.","activity":["Outra descrição."]}', "", report)
        self.assertEqual(report.operations[0].description, "Abri o Continente.")

    def test_only_observed_products_are_recorded(self):
        report = SessionReport("Procura arroz.")
        report.add_activity("Vou consultar o conteúdo da página.")
        elapsed = report.operations[0].elapsed_ms
        snapshot = '- link "Arroz agulha":\n  - /url: /produto/arroz-agulha.html'
        reply = json.dumps({
            "answer": "Encontrei arroz agulha.",
            "products": [
                {"name": "Arroz agulha", "url": "/produto/arroz-agulha.html"},
                {"name": "Arroz agulha", "url": "https://www.continente.pt/produto/inventado.html"},
            ],
            "cart": [{"name": "Arroz agulha", "quantity": 2}],
            "activity": ["Consultei os resultados da pesquisa."],
        })

        answer = read_final_answer(reply, snapshot, report)
        summary = report.finish("test", "completed", answer)
        self.assertEqual(summary.description, "Encontrei arroz agulha.")
        self.assertEqual(len(summary.products), 1)
        self.assertEqual(summary.products[0].url, "https://www.continente.pt/produto/arroz-agulha.html")
        self.assertEqual(summary.cart, [])
        self.assertEqual(summary.operations[0].description, "Consultei os resultados da pesquisa.")
        self.assertEqual(summary.operations[0].elapsed_ms, elapsed)

    def test_text_answer_remains_available_without_structured_products(self):
        report = SessionReport("Procura arroz.")
        self.assertEqual(read_final_answer("O site está indisponível.", "", report), "O site está indisponível.")
        self.assertEqual(report.products, [])


class AgentSessionFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_report_is_requested_after_observing_search_results(self):
        home = "- Page URL: https://www.continente.pt/\n"
        snapshots = [home, home + '- combobox "Pesquisar produtos" [ref=e8]\n'
                     '- heading "Campanha de Natal"\n' + '- link "Promoção"\n' * 300, home,
                     home + '- Page Title: Resultados\n- link "Arroz agulha":\n'
                     '  - /url: /produto/arroz.html\n  - text: "2,00€"']
        browser = SimpleNamespace(
            list_tools=AsyncMock(return_value=SimpleNamespace(tools=[
                SimpleNamespace(name=name, input_schema={"properties": {}}, description="") for name in SEARCH_TOOLS
            ])),
            call_tool=AsyncMock(side_effect=[
                SimpleNamespace(content=[SimpleNamespace(text=text)], is_error=False) for text in snapshots
            ]),
        )

        @asynccontextmanager
        async def connect(**kwargs):
            yield browser

        decisions = [
            {"role": "assistant", "tool_calls": [{"function": {"name": name, "arguments": arguments}}]}
            for name, arguments in [
                ("browser_navigate", {"url": "https://www.continente.pt/"}),
                ("browser_snapshot", {}),
                ("browser_type", {"target": "e8", "text": "arroz", "submit": True}),
                ("browser_snapshot", {}),
            ]
        ]
        decisions.append({"role": "assistant", "content": json.dumps({
            "answer": "Encontrei arroz agulha a 2,00€.",
            "products": [{"name": "Arroz agulha", "url": "/produto/arroz.html"}],
            "activity": ["Abri o Continente.", "Observei a página.", "Pesquisei arroz.", "Li os resultados."],
        })})
        report = SessionReport("Procura arroz.")
        def decide(messages, tools, **kwargs):
            decision = decisions.pop(0)
            if decision.get("tool_calls", [{}])[0].get("function", {}).get("name") == "browser_type":
                observation = messages[-1]["content"]
                self.assertIn('[ref=e8]', observation)
                self.assertNotIn("Campanha de Natal", observation)
            return {"message": decision}

        with patch("agent.orchestrator.connect", connect), patch("agent.orchestrator.chat", side_effect=decide) as chat:
            answer = await run(report.request, search=True, report=report)

        self.assertEqual(answer, "Encontrei arroz agulha a 2,00€.")
        self.assertEqual([product.name for product in report.products], ["Arroz agulha"])
        self.assertEqual(report.operations[-1].description, "Li os resultados.")
        self.assertEqual(chat.call_args.args[1], [])
        self.assertIn("response_schema", chat.call_args.kwargs)
