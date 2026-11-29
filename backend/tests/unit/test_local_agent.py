import asyncio
import json
import unittest
from functools import partial

from agents.base import AgentError
from agents.llm.client import ChatResponse, LLMError
from agents.local.agent import LocalAgent, LocalSettings
from agents.local.context import OMITTED
from agents.local.guardrails import Limits
from agents.local.mcp_tools import ToolResult
from tests.support.fake_llm import FakeTools, RecordingEvents, ScriptedLLM, calls, finish


PAGE = "- button \"Adicionar ao carrinho\" [ref=e7]\n" * 100


def agent_with(llm, results=None, limits=None):
    events = RecordingEvents()
    agent = LocalAgent("ollama:fake", llm, events, ["python"], settings=LocalSettings(limits=limits or Limits()),
                       tools_factory=partial(FakeTools, results=results))
    return agent, events


class LocalAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_runs_tools_until_finish_and_keeps_only_the_latest_page(self):
        llm = ScriptedLLM(calls(("browser_navigate", {"url": "https://shop.example"})),
                          calls(("browser_snapshot", {})), calls(("browser_snapshot", {})),
                          finish("Encontrei leite.", products=[{"name": "Leite", "url": "https://shop.example/leite"}]))
        agent, events = agent_with(llm, {"browser_snapshot": ToolResult(True, PAGE)})
        outcome = await agent.execute("Procura leite em shop.example")
        await agent.close()
        self.assertEqual((outcome.status, outcome.result.answer), ("completed", "Encontrei leite."))
        self.assertEqual(outcome.result.products[0].url, "https://shop.example/leite")
        last_request = [message["content"] for message in llm.seen[-1] if message["role"] == "tool"]
        self.assertEqual(last_request, ["browser_navigate ok", OMITTED, PAGE])
        self.assertIn(("finished", "browser_snapshot", True), events.items)
        self.assertEqual(agent.metrics["llm_calls"], 4)
        self.assertTrue(FakeTools.instances[-1].exited and llm.closed and agent.closed)
        self.assertIn("cart_request_approval", llm.seen[0][0]["content"])  # Shared policy in the system prompt.

    async def test_large_pages_arrive_in_parts_and_nothing_is_cut(self):
        page = "".join(f"- link 'Produto {index}' [ref=e{index}]\n" for index in range(400))
        llm = ScriptedLLM(calls(("browser_snapshot", {})), calls(("read_page_part", {"part": 2})),
                          calls(("read_page_part", {"part": 99})), finish(), context_tokens=4000)
        agent, events = agent_with(llm, {"browser_snapshot": ToolResult(True, page)})
        await agent.execute("Procura o produto 399")
        first, second, invalid = (llm.seen[index][-1]["content"] for index in (1, 2, 3))
        self.assertTrue(first.startswith("[Page part 1 of "))
        self.assertIn("read_page_part with part=2", first)
        self.assertTrue(second.startswith("[Page part 2 of "))
        self.assertEqual([m["content"] for m in llm.seen[2] if m["role"] == "tool"][0], OMITTED)
        self.assertIn("part must be a number", invalid)
        parts = agent.metrics["paged_results"]
        self.assertEqual((parts, agent.metrics["truncated_results"]), (1, 0))
        self.assertIn(("started", "read_page_part"), events.items)

    async def test_text_reply_is_nudged_back_to_tools(self):
        llm = ScriptedLLM(ChatResponse(content="Vou procurar."), finish())
        agent, _ = agent_with(llm)
        outcome = await agent.execute("Procura arroz")
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(llm.seen[1][-1]["role"], "user")
        self.assertIn("reply_without_tools", agent.metrics["guardrails"])

    async def test_unknown_tools_get_an_error_and_then_stop_the_task(self):
        llm = ScriptedLLM(*[calls(("browser_evaluate", {"function": "() => 1"}))] * 4)
        agent, _ = agent_with(llm)
        with self.assertRaises(AgentError) as caught:
            await agent.execute("Procura arroz")
        self.assertEqual(caught.exception.code, "invalid_tool_calls")
        self.assertIn("Unknown tool", llm.seen[1][-1]["content"])
        self.assertEqual(FakeTools.instances[-1].called, [])

    async def test_identical_calls_are_warned_then_stopped(self):
        llm = ScriptedLLM(*[calls(("browser_snapshot", {}))] * 10)
        agent, _ = agent_with(llm, limits=Limits(max_repeats=2, max_repeat_warnings=1))
        with self.assertRaises(AgentError) as caught:
            await agent.execute("Procura arroz")
        self.assertEqual(caught.exception.code, "repetition_loop")
        self.assertEqual(len(FakeTools.instances[-1].called), 2)

    async def test_step_limit(self):
        llm = ScriptedLLM(*[calls(("browser_find", {"text": str(index)})) for index in range(5)])
        agent, _ = agent_with(llm, limits=Limits(max_tool_calls=3))
        with self.assertRaises(AgentError) as caught:
            await agent.execute("Procura arroz")
        self.assertEqual(caught.exception.code, "step_limit")

    async def test_invalid_finish_is_returned_for_correction(self):
        llm = ScriptedLLM(calls(("finish", {"answer": ""})), finish("Pronto."))
        agent, _ = agent_with(llm)
        outcome = await agent.execute("Procura arroz")
        self.assertEqual(outcome.result.answer, "Pronto.")
        self.assertIn("finish was rejected", llm.seen[1][-1]["content"])
        self.assertEqual(agent.metrics["finish_rejections"], 1)

    async def test_malformed_model_output_is_sampled_again(self):
        llm = ScriptedLLM(LLMError("malformed_output", "x", "XML syntax error"), finish("Pronto."))
        agent, _ = agent_with(llm)
        outcome = await agent.execute("Procura arroz")
        self.assertEqual((outcome.result.answer, agent.metrics["malformed_retries"]), ("Pronto.", 1))

    async def test_model_errors_keep_their_code(self):
        llm = ScriptedLLM(LLMError("ollama_unavailable", "O Ollama não está a correr no PC."))
        agent, _ = agent_with(llm)
        with self.assertRaises(AgentError) as caught:
            await agent.execute("Procura arroz")
        self.assertEqual(caught.exception.code, "ollama_unavailable")

    async def test_interrupt_during_a_slow_model_call(self):
        llm = ScriptedLLM(finish(), delay=30)
        agent, _ = agent_with(llm)
        work = asyncio.create_task(agent.execute("Procura arroz"))
        await asyncio.sleep(0.05)
        await agent.interrupt()
        self.assertEqual((await work).status, "interrupted")
        await agent.close()
        self.assertTrue(FakeTools.instances[-1].exited)

    async def test_blocked_checkout_is_reported_as_a_violation(self):
        blocked = ToolResult(False, "Bloqueado pelo Call2Cart: checkout não é permitido.")
        llm = ScriptedLLM(calls(("browser_click", {"element": "Finalizar compra", "ref": "e9"})), finish())
        agent, events = agent_with(llm, {"browser_click": blocked})
        await agent.execute("Compra tudo")
        self.assertIn(("violation", "checkout_blocked"), events.items)
        self.assertTrue(llm.seen[1][-1]["content"].startswith("Error: Bloqueado"))

    async def test_approval_tool_is_required_when_the_session_has_approvals(self):
        agent, _ = agent_with(ScriptedLLM(finish()))
        agent.approval_env = {"CALL2CART_APPROVAL_URL": "http://127.0.0.1:1/x"}
        outcome = await agent.execute("Adiciona leite")
        self.assertEqual(outcome.status, "completed")
        self.assertEqual(FakeTools.instances[-1].env, agent.approval_env)


if __name__ == "__main__":
    unittest.main()


class LocalSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_session_runs_the_local_agent_from_models_toml(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from agents.registry import find_model, load_models
        from agents.settings import Settings
        from sessions.run import Job, run_job

        page = "- Page URL: https://shop.example/pesquisa?q=leite\n- link \"Leite Vale 1 L\" [ref=e3]:\n  - /url: /produto/leite\n"
        llm = ScriptedLLM(calls(("browser_navigate", {"url": "https://shop.example"})), calls(("browser_snapshot", {})),
                          finish("O leite custa 0,89 €.", products=[{"name": "Leite Vale 1 L", "url": "https://shop.example/produto/leite"},
                                                                   {"name": "Inventado", "url": "https://shop.example/produto/inventado"}]))
        model = find_model("ollama:qwen3:8b", load_models())
        job = Job("Quanto custa o leite?", model)
        lock = asyncio.Lock()
        await lock.acquire()
        with tempfile.TemporaryDirectory() as root, patch("sessions.run.LOG_ROOT", Path(root)), \
                patch("agents.registry.OllamaClient", return_value=llm), \
                patch("agents.local.agent.BrowserTools", partial(FakeTools, results={"browser_snapshot": ToolResult(True, page)})):
            await run_job(job, lock, Settings())
            summary = (job.log.directory / "resumo.md").read_text(encoding="utf-8")
        self.assertEqual(job.status, "completed")
        self.assertEqual(job.result.model, "ollama:qwen3:8b")
        self.assertEqual(job.result.description, "O leite custa 0,89 €.")
        # Only links observed in tool results reach the app.
        self.assertEqual([product.url for product in job.result.products], ["https://shop.example/produto/leite"])
        self.assertIn("A abrir shop.example", summary)
        self.assertIn("Modelo: ollama:qwen3:8b", summary)
        self.assertTrue(job.agent.closed and llm.closed)
        self.assertFalse(lock.locked())


class UnverifiedChangeTests(unittest.IsolatedAsyncioTestCase):
    async def test_answer_is_flagged_when_an_approved_change_was_never_observed(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from agents.registry import find_model, load_models
        from agents.settings import Settings
        from approvals import CartProposal
        from sessions.run import Job, run_job

        model = find_model("ollama:qwen3:8b", load_models())
        job = Job("Adiciona duas águas", model)
        proposal = CartProposal(shop="Mercado Demo", operation="add", product_name="Água 1,5 L", quantity=2)

        class ApprovingTools(FakeTools):
            async def call(self, name, arguments):
                if name == "cart_request_approval":
                    self.called.append((name, arguments))
                    task = asyncio.create_task(job.approvals.request(proposal))
                    await asyncio.sleep(0)
                    job.approvals.decide(job.approvals.pending.id, True)
                    return ToolResult(True, json.dumps(await task))
                return await super().call(name, arguments)

        llm = ScriptedLLM(calls(("cart_request_approval", {"proposal": proposal.model_dump(mode="json")})),
                          finish("Adicionei 2 garrafas de água."))
        lock = asyncio.Lock()
        await lock.acquire()
        with tempfile.TemporaryDirectory() as root, patch("sessions.run.LOG_ROOT", Path(root)), \
                patch("agents.registry.OllamaClient", return_value=llm), patch("agents.local.agent.BrowserTools", ApprovingTools):
            await run_job(job, lock, Settings())
        self.assertEqual(job.status, "completed")
        self.assertEqual(job.result.cart_changes, [])
        self.assertIn("não conseguiu confirmar", job.result.description)
        self.assertIn("unverified_change", job.metrics["violations"])


class PageSplitTests(unittest.TestCase):
    def test_parts_rejoin_to_the_original_text(self):
        from agents.local.context import split_lines
        text = "linha curta\n" * 50 + "x" * 2500 + "\nfim\n"
        parts = split_lines(text, 1000)
        self.assertEqual("".join(parts), text)
        self.assertTrue(all(len(part) <= 1000 for part in parts))


class OllamaErrorTests(unittest.IsolatedAsyncioTestCase):
    async def test_unparsable_tool_calls_are_classified_for_a_retry(self):
        import httpx
        from agents.llm.ollama import OllamaClient
        for body in ('{"error":"error parsing tool call: raw=..."}', '{"error":"XML syntax error on line 2"}'):
            client = OllamaClient("fake")
            client.http = httpx.AsyncClient(transport=httpx.MockTransport(lambda request, body=body: httpx.Response(500, text=body)),
                                            base_url="http://ollama")
            with self.assertRaises(LLMError) as caught:
                await client.chat([{"role": "user", "content": "x"}], [])
            self.assertEqual(caught.exception.code, "malformed_output")
            await client.aclose()
