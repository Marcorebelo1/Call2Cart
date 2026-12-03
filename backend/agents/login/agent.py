"""LoginAgent: o loop auxiliar de login.

  store address → [model → tool calls → MCP results]* → finish(status, message)

The model decides every step. This loop runs the tools it asks for, answers
the login MCP server's questions (the values, and waiting for the person) out
of the model's sight, hides the values from every result before the model or
the log reads it, and checks the claimed result against what happened: a
"logged_in" needs a confirmed login_fill followed by a submission.
"""

import asyncio
import os
from contextlib import suppress
from dataclasses import dataclass, field
from time import monotonic, perf_counter
from typing import Awaitable, Callable

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import MCPError

from agents.base import AgentError
from agents.llm.client import ChatResponse, LLMClient, LLMError
from agents.local.context import PAGE_TOOL, PAGE_TOOL_SCHEMA, Conversation
from agents.local.guardrails import Guardrails, Limits
from agents.local.mcp_tools import BrowserTools, ToolResult, as_llm_tool
from agents.login.values import LoginValues
from mcp_server.launch import BACKEND
from mcp_server.login.captcha_guard import NOTE as CAPTCHA_NOTE
from mcp_server.login.server import PUBLIC_TOOLS
from mcp_server.middleware.cart_guard import element_labels, target_ref
from mcp_server.login.tools import PERSON_PROMPT, VALUE_PROMPT


PROMPT = (BACKEND / "agents" / "login" / "prompt.md").read_text(encoding="utf-8")
STATUSES = ("logged_in", "already_logged_in", "unsure", "failed")
FINISH_TOOL = {"type": "function", "function": {
    "name": "finish",
    "description": "End the login with its result. Call it exactly once.",
    "parameters": {"type": "object", "properties": {
        "status": {"type": "string", "enum": list(STATUSES)},
        "message": {"type": "string", "description": "One or two short sentences in Portuguese for the person."},
    }, "required": ["status", "message"]},
}}
NUDGE = "Continue the login with a tool call. When it is done or cannot be done, call finish with status and message."
MAX_FINISH_REJECTIONS = 3
MAX_MALFORMED_RETRIES = 2
SUBMIT_TOOLS = {"browser_click", "browser_press_key"}

AskPerson = Callable[[str, str], Awaitable[bool]]


@dataclass
class LoginOutcome:
    status: str        # logged_in | already_logged_in | not_confirmed | failed | cancelled
    message: str
    evidence: dict = field(default_factory=dict)


class LoginTools(BrowserTools):
    """BrowserTools whose MCP session answers the login server's elicitations."""

    def __init__(self, command: list[str], allowed: set[str], answer, *, startup_timeout: float = 90):
        super().__init__(command, allowed, startup_timeout=startup_timeout)
        self.answer = answer

    async def __aenter__(self):
        parameters = StdioServerParameters(command=self.command[0], args=self.command[1:], cwd=str(BACKEND),
                                           env=dict(os.environ))
        errors = self.stack.enter_context(open(os.devnull, "w"))
        try:
            read, write = await self.stack.enter_async_context(stdio_client(parameters, errlog=errors))
            self.session = await self.stack.enter_async_context(
                ClientSession(read, write, elicitation_callback=self.elicited))
            await asyncio.wait_for(self.session.initialize(), self.startup_timeout)
            listed = await asyncio.wait_for(self.session.list_tools(), self.startup_timeout)
            self.schemas = [as_llm_tool(tool) for tool in listed.tools if tool.name in self.allowed]
        except BaseException:
            await self.stack.aclose()
            raise
        return self

    async def elicited(self, context, params) -> types.ElicitResult:
        value = await self.answer(getattr(params, "message", "") or "")
        if value is None:
            return types.ElicitResult(action="decline")
        return types.ElicitResult(action="accept", content={"value": value})


class LoginAgent:
    def __init__(self, llm: LLMClient, command: list[str], values: LoginValues, ask_person: AskPerson, *,
                 max_tool_calls: int = 60, task_timeout: float = 900, startup_timeout: float = 90,
                 tools_factory=LoginTools, on_step: Callable[[dict], None] | None = None):
        self.llm, self.command, self.values, self.ask_person = llm, command, values, ask_person
        self.limits = Limits(max_tool_calls=max_tool_calls)
        self.task_timeout, self.startup_timeout = task_timeout, startup_timeout
        self.tools_factory, self.on_step = tools_factory, on_step or (lambda step: None)
        self.stop = asyncio.Event()
        self.filled: list[str] = []
        self.labels: dict[str, list[str]] = {}   # ref → names, from the latest snapshot, for the summary.
        self.submitted = False
        self.waited = 0.0
        self.started = monotonic()
        self.metrics = {"model": getattr(llm, "model", ""), "llm_calls": 0, "prompt_tokens": 0, "output_tokens": 0}

    # Answers to the login MCP server; the model never sees these values.
    async def answer(self, prompt: str) -> str | None:
        if prompt.startswith(VALUE_PROMPT):
            return self.values.get(prompt[len(VALUE_PROMPT):]) or None
        if prompt.startswith(PERSON_PROMPT):
            kind, _, reason = prompt[len(PERSON_PROMPT):].partition(":")
            start = monotonic()
            try:
                answered = await self.ask_person(kind, self.values.hide(reason))
            finally:
                self.waited += monotonic() - start
            return "done" if answered else None
        return None

    def cancel(self):
        self.stop.set()

    async def run(self, store_url: str) -> LoginOutcome:
        try:
            tools = self.tools_factory(self.command, PUBLIC_TOOLS, self.answer, startup_timeout=self.startup_timeout)
            async with tools:
                return await self.loop(store_url, tools)
        except (OSError, TimeoutError, MCPError) as error:
            raise AgentError("mcp_startup", "Não foi possível iniciar as ferramentas do browser.") from error

    async def loop(self, store_url: str, tools) -> LoginOutcome:
        names = {schema["function"]["name"] for schema in tools.schemas}
        if not {"browser_navigate", "browser_snapshot", "login_fill", "login_ask_person"} <= names:
            raise AgentError("mcp_configuration", "O catálogo MCP de login não tem as ferramentas esperadas.")
        guard = Guardrails(self.limits, names | {"finish", PAGE_TOOL})
        conversation = Conversation(PROMPT, f"Log the person into the store at {store_url}", self.llm.context_tokens)
        schemas = [*tools.schemas, PAGE_TOOL_SCHEMA, FINISH_TOOL]
        rejections = 0
        while not self.stop.is_set():
            if monotonic() - self.started - self.waited > self.task_timeout:
                raise AgentError("task_timeout", "O login excedeu o tempo disponível.")
            response = await self.chat(conversation.messages, schemas)
            if response is None:
                break
            conversation.assistant(response.content, response.tool_calls)
            if not response.tool_calls:
                guard.reply_without_tools()  # Counts, and stops a model that never calls tools.
                conversation.user(NUDGE)
                continue
            for call in response.tool_calls:
                if self.stop.is_set():
                    break
                problem = guard.check(call.name, call.arguments)
                if problem:
                    conversation.tool(call.name, call.id, "Error: " + problem)
                elif call.name == "finish":
                    outcome = self.finish(call.arguments)
                    if outcome:
                        return outcome
                    rejections += 1
                    if rejections >= MAX_FINISH_REJECTIONS:
                        raise AgentError("invalid_result", "O modelo não devolveu um resultado de login válido.")
                    conversation.tool("finish", call.id, f"Error: status must be one of {', '.join(STATUSES)}.")
                elif call.name == PAGE_TOOL:
                    conversation.page_part(call.id, call.arguments)
                else:
                    result = await self.run_tool(call.name, call.arguments, tools)
                    conversation.tool(call.name, call.id, result.text if result.ok else "Error: " + result.text)
        return LoginOutcome("cancelled", "Login cancelado.", self.evidence())

    async def run_tool(self, name: str, arguments: dict, tools) -> ToolResult:
        start = perf_counter()
        try:
            result = await tools.call(name, arguments)
        except MCPError as error:
            result = ToolResult(False, str(error))
        result = ToolResult(result.ok, self.values.hide(result.text))
        labels = element_labels(result.text)
        if labels:
            self.labels = labels if name == "browser_snapshot" else {**self.labels, **labels}
        self.observe(name, arguments, result)
        self.on_step({"tool": name, "ok": result.ok, "duration_ms": round((perf_counter() - start) * 1000),
                      "detail": self.describe(name, arguments, result)})
        return result

    def observe(self, name: str, arguments: dict, result: ToolResult):
        """Evidence for the result: which values were confirmed, and a submission after the last one."""
        if not result.ok:
            return
        if name == "login_fill":
            self.filled.append(str(arguments.get("value")))
            self.submitted = "Enter was pressed" in result.text
        elif self.filled and name in SUBMIT_TOOLS and (name == "browser_click" or arguments.get("key") == "Enter"):
            self.submitted = True

    def describe(self, name: str, arguments: dict, result: ToolResult) -> str:
        """One short line for the login summary: what was used, never a value."""
        ref = target_ref(arguments)
        label = next((text for text in self.labels.get(ref, []) if text), "") if ref else ""
        element = str(arguments.get("element") or label or ref or "")[:60]
        if name == "login_fill":
            detail = f"{arguments.get('value')} em {element!r}"
        elif name == "browser_navigate":
            detail = str(arguments.get("url", ""))[:120]
        elif name in {"browser_click", "browser_type", "browser_select_option", "browser_hover"}:
            detail = repr(element)
        elif name == "login_ask_person":
            detail = f"{arguments.get('kind', '')}: {self.values.hide(str(arguments.get('reason', '')))[:120]}"
        else:
            detail = ""
        if CAPTCHA_NOTE in result.text:
            detail += " [CAPTCHA visível na página]"
        if not result.ok:
            detail += " → " + result.text[:160]
        return detail.strip()

    def evidence(self) -> dict:
        return {"filled": self.filled, "submitted": self.submitted}

    def finish(self, arguments: dict) -> LoginOutcome | None:
        status, message = arguments.get("status"), str(arguments.get("message") or "").strip()[:300]
        if status not in STATUSES:
            return None
        message = self.values.hide(message)
        if status == "already_logged_in" and self.filled:
            status = "logged_in"
        if status == "logged_in" and not (self.filled and self.submitted):
            return LoginOutcome("not_confirmed", "O agente indica sessão iniciada, mas não houve um preenchimento "
                                "confirmado seguido de submissão. Verifica no browser.", self.evidence())
        if status == "unsure":
            return LoginOutcome("not_confirmed", message or "O resultado do login não ficou claro.", self.evidence())
        return LoginOutcome(status, message, self.evidence())

    async def chat(self, messages: list[dict], schemas: list[dict]) -> ChatResponse | None:
        for attempt in range(MAX_MALFORMED_RETRIES + 1):
            try:
                return await self.chat_once(messages, schemas)
            except AgentError as error:
                if error.code != "malformed_output" or attempt == MAX_MALFORMED_RETRIES:
                    raise

    async def chat_once(self, messages: list[dict], schemas: list[dict]) -> ChatResponse | None:
        """One model call that a cancellation can interrupt; None when stopped."""
        call = asyncio.create_task(self.llm.chat(messages, schemas))
        stopped = asyncio.create_task(self.stop.wait())
        try:
            await asyncio.wait({call, stopped}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            stopped.cancel()
        if not call.done():
            call.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await call
            return None
        try:
            response = call.result()
        except LLMError as error:
            raise AgentError(error.code, str(error)) from None
        self.metrics["llm_calls"] += 1
        self.metrics["prompt_tokens"] += response.prompt_tokens
        self.metrics["output_tokens"] += response.output_tokens
        return response
