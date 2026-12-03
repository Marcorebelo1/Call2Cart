"""Login pelo agente: valores escondidos, domínio, CAPTCHA, resultado e serviço HTTPS."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient
from fastmcp.exceptions import ToolError

from agents.local.mcp_tools import ToolResult
from agents.login.agent import LoginAgent
from agents.login.config import LoginConfig, load_config
from agents.login.values import LoginValues
from api import login_service
from mcp_server.login.captcha_guard import CaptchaBlocked, CaptchaGuard
from mcp_server.login.server import PUBLIC_TOOLS, playwright_arguments
from mcp_server.login.tools import PERSON_PROMPT, VALUE_PROMPT, current_url, login_server, same_site
from tests.support.fake_llm import ScriptedLLM, calls


EMAIL, PASSWORD = "ana.silva@example.test", "Pw-Secret-91!"


def finish(status, message="Feito."):
    return calls(("finish", {"status": status, "message": message}))


class FakeLoginTools:
    """The login MCP server as the loop sees it: login_fill asks the loop for the value."""

    def __init__(self, command, allowed, answer, *, startup_timeout=90, page=""):
        self.answer, self.page = answer, page
        self.schemas = [{"type": "function", "function": {"name": name, "parameters": {"type": "object"}}}
                        for name in sorted(PUBLIC_TOOLS)]
        self.typed: list[str] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def call(self, name, arguments):
        if name == "login_fill":
            value = await self.answer(VALUE_PROMPT + arguments["value"])
            if value is None:
                return ToolResult(False, "no value")
            self.typed.append(value)
            return ToolResult(True, f"The {arguments['value']} was typed and confirmed.")
        if name == "login_ask_person":
            done = await self.answer(PERSON_PROMPT + arguments["kind"] + ":reason")
            return ToolResult(done is not None, "answered" if done else "no answer")
        if name == "browser_snapshot":
            return ToolResult(True, self.page)
        return ToolResult(True, f"{name} ok")


def agent_with(llm, values=None, ask=None, page=""):
    async def default_ask(kind, reason):
        return True
    tools = []

    def factory(*args, **kwargs):
        tools.append(FakeLoginTools(*args, page=page, **kwargs))
        return tools[-1]
    agent = LoginAgent(llm, ["python"], values or LoginValues(EMAIL, PASSWORD), ask or default_ask,
                       tools_factory=factory)
    return agent, tools


class LoginValuesTests(unittest.TestCase):
    def test_values_are_hidden_also_when_url_encoded(self):
        values = LoginValues(EMAIL, PASSWORD, code="123456")
        text = f"textbox: {EMAIL}\nPage URL: https://x.pt/done?e=ana.silva%40example.test&p=Pw-Secret-91%21 code 123456"
        hidden = values.hide(text)
        for secret in (EMAIL, PASSWORD, "ana.silva%40example.test", "Pw-Secret-91%21", "123456"):
            self.assertNotIn(secret, hidden)
        self.assertIn("[IDENTIFIER]", hidden)
        self.assertIn("[PASSWORD]", hidden)
        self.assertIn("[CODE]", hidden)


class LoginToolsHelpersTests(unittest.TestCase):
    def test_same_site_accepts_the_store_and_its_subdomains_only(self):
        store = "https://www.continente.pt/"
        self.assertTrue(same_site("https://www.continente.pt/login/", store))
        self.assertTrue(same_site("https://login.continente.pt/x", store))
        self.assertFalse(same_site("https://continente.pt.evil.example/", store))
        self.assertFalse(same_site("https://evil-continente.pt/", store))
        self.assertFalse(same_site("", store))

    def test_current_tab_url(self):
        text = "### Open tabs\n- 0: [Loja](https://a.example/)\n- 1: (current) [Login] (https://www.shop.pt/login/)"
        self.assertEqual(current_url(text), "https://www.shop.pt/login/")

    def test_playwright_gets_the_testing_capability_and_the_persistent_profile(self):
        args = playwright_arguments(None, headed=True)
        self.assertIn("--user-data-dir", args)
        self.assertEqual(args[-2:], ("--caps", "testing"))
        self.assertNotIn("--headless", args)


class FakeBrowser:
    def __init__(self, url="https://www.shop.pt/login/", verify_ok=True):
        self.url, self.verify_ok, self.calls = url, verify_ok, []

    async def call_tool(self, name, arguments, raise_on_error=True):
        self.calls.append((name, arguments))
        text = {"browser_tabs": f"- 0: (current) [Login] ({self.url})"}.get(name, "")
        error = name == "browser_verify_value" and not self.verify_ok
        if error:
            text = f'Expected value "{arguments["value"]}", but got ""'
        return SimpleNamespace(is_error=error, content=[SimpleNamespace(text=text)])


class FakeContext:
    def __init__(self, value):
        self.value, self.prompts = value, []

    async def elicit(self, message, response_type):
        self.prompts.append(message)
        if self.value is None:
            return SimpleNamespace(action="decline")
        return SimpleNamespace(action="accept", data=self.value)


async def tool(server, name):
    return (await server.get_tool(name)).fn


class LoginFillTests(unittest.IsolatedAsyncioTestCase):
    async def test_fills_and_verifies_without_returning_the_value(self):
        browser = FakeBrowser()
        fill = await tool(login_server(browser, "https://www.shop.pt/"), "login_fill")
        result = await fill("e5", "Palavra-passe", "password", FakeContext(PASSWORD), submit=True)
        self.assertNotIn(PASSWORD, result)
        self.assertIn("confirmed", result)
        self.assertEqual([name for name, _ in browser.calls],
                         ["browser_tabs", "browser_type", "browser_verify_value", "browser_press_key"])

    async def test_password_is_typed_only_once(self):
        fill = await tool(login_server(FakeBrowser(), "https://www.shop.pt/"), "login_fill")
        await fill("e5", "Palavra-passe", "password", FakeContext(PASSWORD))
        with self.assertRaisesRegex(ToolError, "only once|already typed once"):
            await fill("e5", "Palavra-passe", "password", FakeContext(PASSWORD))

    async def test_refuses_other_domains_before_asking_for_the_value(self):
        context = FakeContext(PASSWORD)
        fill = await tool(login_server(FakeBrowser("https://evil.example/login"), "https://www.shop.pt/"), "login_fill")
        with self.assertRaisesRegex(ToolError, "store's own pages"):
            await fill("e5", "Palavra-passe", "password", context)
        self.assertEqual(context.prompts, [])

    async def test_a_failed_verification_does_not_leak_the_value(self):
        fill = await tool(login_server(FakeBrowser(verify_ok=False), "https://www.shop.pt/"), "login_fill")
        with self.assertRaises(ToolError) as caught:
            await fill("e4", "Email", "identifier", FakeContext(EMAIL))
        self.assertNotIn(EMAIL, str(caught.exception))

    async def test_code_needs_the_person_first(self):
        fill = await tool(login_server(FakeBrowser(), "https://www.shop.pt/"), "login_fill")
        with self.assertRaisesRegex(ToolError, "login_ask_person"):
            await fill("e9", "Código", "code", FakeContext(None))


class CaptchaGuardTests(unittest.TestCase):
    def test_blocks_captcha_controls_by_name_and_by_reference(self):
        guard = CaptchaGuard()
        guard.labels = {"f2e5": ["Não sou um robô", ""], "e4": ["Email", ""]}
        with self.assertRaises(CaptchaBlocked):
            guard.check("browser_click", {"target": "f2e5", "element": "caixa"})
        with self.assertRaises(CaptchaBlocked):
            guard.check("browser_click", {"target": "e99", "element": "reCAPTCHA checkbox"})
        guard.check("browser_click", {"target": "e4", "element": "Email"})
        guard.check("browser_snapshot", {})

    def test_a_snapshot_with_a_captcha_gets_a_note_for_the_model(self):
        guard = CaptchaGuard()
        page = '- iframe [ref=f3e1]:\n  - checkbox "Não sou um robô" [ref=f3e2]\n- button "Avançar" [ref=e9]'
        result = SimpleNamespace(content=[SimpleNamespace(text=page)])

        async def call_next(context):
            return result
        context = SimpleNamespace(message=SimpleNamespace(name="browser_snapshot", arguments={}))
        asyncio.run(guard.on_call_tool(context, call_next))
        self.assertIn("human_check", result.content[0].text)
        plain = SimpleNamespace(content=[SimpleNamespace(text='- button "Avançar" [ref=e9]')])

        async def plain_next(context):
            return plain
        asyncio.run(guard.on_call_tool(context, plain_next))
        self.assertNotIn("human_check", plain.content[0].text)


class LoginAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_step_login_confirmed_and_values_never_reach_the_model(self):
        llm = ScriptedLLM(calls(("browser_navigate", {"url": "https://www.shop.pt/"})),
                          calls(("login_fill", {"target": "e4", "element": "Email", "value": "identifier"})),
                          calls(("browser_click", {"target": "e5", "element": "Avançar"})),
                          calls(("login_fill", {"target": "e7", "element": "Password", "value": "password"})),
                          calls(("browser_click", {"target": "e8", "element": "Entrar"})),
                          calls(("browser_snapshot", {})),
                          finish("logged_in", "Sessão iniciada."))
        agent, tools = agent_with(llm, page=f"- textbox \"Email\" [ref=e4]: {EMAIL}")
        outcome = await agent.run("https://www.shop.pt/")
        self.assertEqual(outcome.status, "logged_in")
        self.assertEqual(tools[0].typed, [EMAIL, PASSWORD])
        seen = str(llm.seen)
        self.assertNotIn(EMAIL, seen)
        self.assertNotIn(PASSWORD, seen)
        self.assertIn("[IDENTIFIER]", seen)

    async def test_logged_in_without_a_submission_is_not_confirmed(self):
        llm = ScriptedLLM(calls(("login_fill", {"target": "e7", "element": "Password", "value": "password"})),
                          finish("logged_in"))
        agent, _ = agent_with(llm)
        self.assertEqual((await agent.run("https://www.shop.pt/")).status, "not_confirmed")

    async def test_already_logged_in_and_unsure(self):
        agent, _ = agent_with(ScriptedLLM(finish("already_logged_in")))
        self.assertEqual((await agent.run("https://www.shop.pt/")).status, "already_logged_in")
        agent, _ = agent_with(ScriptedLLM(finish("unsure")))
        self.assertEqual((await agent.run("https://www.shop.pt/")).status, "not_confirmed")

    async def test_code_comes_from_the_person(self):
        values = LoginValues(EMAIL, PASSWORD)

        async def ask(kind, reason):
            values.code = "4321"
            return True
        llm = ScriptedLLM(calls(("login_ask_person", {"kind": "code"})),
                          calls(("login_fill", {"target": "e9", "element": "Código", "value": "code", "submit": True})),
                          finish("unsure"))
        agent, tools = agent_with(llm, values=values, ask=ask)
        await agent.run("https://www.shop.pt/")
        self.assertEqual(tools[0].typed, ["4321"])
        self.assertGreaterEqual(agent.waited, 0)


class LoginServiceTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict("os.environ", {"CALL2CART_API_TOKEN": "test-token-123",
                                                  "CALL2CART_BROWSER_MODE": "isolated"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.body = {"store_url": "https://www.shop.pt/", "identifier": EMAIL, "password": PASSWORD}
        self.auth = {"Authorization": "Bearer test-token-123"}

    def test_requires_the_token_and_https(self):
        with TestClient(login_service.app, base_url="https://testserver") as client:
            self.assertEqual(client.post("/login/sessions", json=self.body).status_code, 401)
        with TestClient(login_service.app, base_url="http://testserver") as client:
            response = client.post("/login/sessions", json=self.body, headers=self.auth)
            self.assertEqual(response.json()["detail"]["code"], "https_required")

    def test_refuses_bad_store_urls(self):
        with TestClient(login_service.app, base_url="https://testserver") as client:
            response = client.post("/login/sessions", json={**self.body, "store_url": "http://shop.pt"}, headers=self.auth)
            self.assertEqual(response.status_code, 422)

    def test_config_file_is_valid(self):
        self.assertIsInstance(load_config(), LoginConfig)


if __name__ == "__main__":
    unittest.main()
