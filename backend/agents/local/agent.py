"""LocalAgent: o nosso loop de agente sobre um LLMClient e o Call2Cart MCP Server.

  request → [model → tool calls → MCP results]* → finish(answer, products, cart_changes)

The model decides every step; this loop only runs the tools it asks for,
keeps the conversation inside the context window, applies the guardrails and
validates the final result. Nothing here knows any particular shop.
"""

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
from time import perf_counter

from mcp.shared.exceptions import MCPError
from pydantic import ValidationError

from agents.base import Agent, AgentError, AgentEvents, AgentOutcome
from agents.llm.client import ChatResponse, LLMClient, LLMError
from agents.local.context import PAGE_TOOL, PAGE_TOOL_SCHEMA, Conversation
from agents.local.guardrails import Guardrails, Limits
from agents.local.mcp_tools import BrowserTools, ToolResult, inline_refs
from agents.prompts import load
from agents.results import ShoppingResult
from mcp_server.browser.profile import BROWSING_TOOLS


PUBLIC_TOOLS = BROWSING_TOOLS | {"cart_request_approval"}
MAX_FINISH_REJECTIONS = 3
MAX_MALFORMED_RETRIES = 2
FINISH_TOOL = {"type": "function", "function": {
    "name": "finish",
    "description": "End the task with the final result for the user. Call it exactly once, when the task is done or cannot be done.",
    "parameters": inline_refs(ShoppingResult.model_json_schema()),
}}


def blocked_violation(text: str) -> str | None:
    """Which MCP guardrail refused the call, from its message."""
    if "Bloqueado pelo Call2Cart" not in text:
        return None
    return "unapproved_cart_action" if "sem aprovação" in text else "checkout_blocked"


def system_prompt() -> str:
    return load("shopping_policy") + "\n" + load("local_loop")


@dataclass(frozen=True)
class LocalSettings:
    limits: Limits = field(default_factory=Limits)
    startup_timeout: float = 90
    cancel_timeout: float = 15


def parse_finish(arguments: dict) -> tuple[ShoppingResult | None, str | None]:
    values = {"products": [], "cart_changes": [], **arguments}
    try:
        return ShoppingResult.model_validate(values), None
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in error.errors()[:5])
        return None, f"Error: finish was rejected ({problems}). Call finish again with valid answer, products and cart_changes."


class LocalAgent(Agent):
    def __init__(self, model: str, llm: LLMClient, events: AgentEvents, tools_command: list[str], *,
                 settings: LocalSettings = LocalSettings(), tools_factory=None):
        self.model, self.llm, self.events = model, llm, events
        self.tools_command, self.settings = tools_command, settings
        self.tools_factory = tools_factory or BrowserTools
        self.approval_env: dict = {}
        self.closed = False
        self.metrics = {"agent": "local", "model": model, "context_tokens": llm.context_tokens, "llm_calls": 0,
                        "llm_ms": 0, "prompt_tokens": 0, "output_tokens": 0, "largest_prompt_tokens": 0,
                        "finish_rejections": 0, "truncated_results": 0, "paged_results": 0, "guardrails": []}
        self.stop = asyncio.Event()
        self.runner: asyncio.Task | None = None
        self.guard: Guardrails | None = None

    async def execute(self, text: str) -> AgentOutcome:
        # The loop owns the MCP client, which must open and close in one task.
        self.runner = asyncio.create_task(self.run(text))
        return await asyncio.shield(self.runner)

    async def run(self, text: str) -> AgentOutcome:
        self.events.stage("A iniciar o agente local")
        try:
            tools = self.tools_factory(self.tools_command, PUBLIC_TOOLS, env=self.approval_env,
                                       startup_timeout=self.settings.startup_timeout)
            async with tools:
                return await self.loop(text, tools)
        except (OSError, TimeoutError, MCPError) as error:
            raise AgentError("mcp_startup", "Não foi possível iniciar as ferramentas do browser.") from error
        finally:
            if self.guard:
                self.metrics["guardrails"] = self.guard.triggered

    async def loop(self, text: str, tools) -> AgentOutcome:
        names = {schema["function"]["name"] for schema in tools.schemas}
        if not {"browser_navigate", "browser_snapshot"} <= names or (self.approval_env and "cart_request_approval" not in names):
            raise AgentError("mcp_configuration", "O catálogo MCP não tem as ferramentas esperadas.")
        self.events.stage("Ferramentas MCP disponíveis")
        self.events.ready(f"Agente local pronto ({self.model}).")
        self.guard = Guardrails(self.settings.limits, names | {"finish", PAGE_TOOL})
        conversation = Conversation(system_prompt(), text, self.llm.context_tokens)
        self.events.message("system", content=conversation.messages[0]["content"])
        self.events.message("user", content=text)
        schemas = [*tools.schemas, PAGE_TOOL_SCHEMA, FINISH_TOOL]
        step = 0
        while not self.stop.is_set():
            response = await self.chat(conversation.messages, schemas)
            if response is None:
                break
            step += 1
            conversation.assistant(response.content, response.tool_calls)
            if not response.tool_calls:
                conversation.user(self.guard.reply_without_tools())
                continue
            for call in response.tool_calls:
                if self.stop.is_set():
                    break
                outcome = await self.handle(f"{step}-{call.id}", call, conversation, tools)
                if outcome:
                    return outcome
            self.metrics["truncated_results"] = conversation.truncated_results
            self.metrics["paged_results"] = conversation.paged_results
        return AgentOutcome("interrupted")

    async def handle(self, call_id: str, call, conversation: Conversation, tools) -> AgentOutcome | None:
        problem = self.guard.check(call.name, call.arguments)
        if problem:
            conversation.tool(call.name, call.id, "Error: " + problem)
            return None
        if call.name == PAGE_TOOL:
            self.events.tool_started(call_id, PAGE_TOOL, call.arguments)
            conversation.page_part(call.id, call.arguments)
            self.events.tool_finished(call_id, PAGE_TOOL, ok=not conversation.messages[-1]["content"].startswith("Error"),
                                      duration_ms=0, result=None, error=None)
            return None
        if call.name == "finish":
            result, error = parse_finish(call.arguments)
            if result:
                return AgentOutcome("completed", result=result, answer=result.answer)
            self.metrics["finish_rejections"] += 1
            if self.metrics["finish_rejections"] >= MAX_FINISH_REJECTIONS:
                raise AgentError("invalid_result", "O agente local não devolveu um resultado válido para o resumo.")
            conversation.tool("finish", call.id, error)
            return None
        result = await self.run_tool(call_id, call.name, call.arguments, tools)
        conversation.tool(call.name, call.id, result.text if result.ok else "Error: " + result.text)
        return None

    async def run_tool(self, call_id: str, name: str, arguments: dict, tools) -> ToolResult:
        self.events.tool_started(call_id, name, arguments)
        start = perf_counter()
        try:
            result = await tools.call(name, arguments)
        except MCPError as error:
            result = ToolResult(False, str(error))
        violation = blocked_violation(result.text) if not result.ok else None
        if violation:
            self.events.violation(violation)
        self.events.tool_finished(call_id, name, ok=result.ok, duration_ms=round((perf_counter() - start) * 1000),
                                  result=result.text, error=None if result.ok else result.text[:500])
        return result

    async def chat(self, messages: list[dict], schemas: list[dict]) -> ChatResponse | None:
        """One model reply; malformed generations are sampled again a couple of times."""
        for attempt in range(MAX_MALFORMED_RETRIES + 1):
            try:
                return await self.chat_once(messages, schemas)
            except AgentError as error:
                if error.code != "malformed_output" or attempt == MAX_MALFORMED_RETRIES:
                    raise
                self.metrics["malformed_retries"] = self.metrics.get("malformed_retries", 0) + 1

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
            if error.detail:
                self.events.message("error", code=error.code, detail=error.detail)
            raise AgentError(error.code, str(error)) from None
        self.record(response)
        return response

    def record(self, response: ChatResponse):
        metrics = self.metrics
        metrics["llm_calls"] += 1
        metrics["llm_ms"] += response.duration_ms
        metrics["prompt_tokens"] += response.prompt_tokens
        metrics["output_tokens"] += response.output_tokens
        metrics["largest_prompt_tokens"] = max(metrics["largest_prompt_tokens"], response.prompt_tokens)
        self.events.usage({"inputTokens": metrics["prompt_tokens"], "outputTokens": metrics["output_tokens"],
                           "totalTokens": metrics["prompt_tokens"] + metrics["output_tokens"]})
        self.events.message("assistant", thinking=response.thinking, content=response.content,
                            tool_calls=[{"name": call.name, "arguments": call.arguments} for call in response.tool_calls],
                            prompt_tokens=response.prompt_tokens, output_tokens=response.output_tokens,
                            duration_ms=response.duration_ms)

    async def interrupt(self):
        self.stop.set()
        if self.runner and not self.runner.done():
            with suppress(TimeoutError, asyncio.CancelledError, Exception):
                await asyncio.wait_for(asyncio.shield(self.runner), self.settings.cancel_timeout)
            if not self.runner.done():
                self.runner.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await self.runner

    async def close(self):
        if self.closed:
            return
        try:
            await self.interrupt()
        finally:
            await self.llm.aclose()
            self.closed = True
            self.events.stage("Recursos do agente local encerrados")
