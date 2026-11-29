"""LLM e ferramentas falsas para testar o LocalAgent sem Ollama nem browser."""

import asyncio

from agents.llm.client import ChatResponse, ToolCall
from agents.local.mcp_tools import ToolResult


def calls(*pairs) -> ChatResponse:
    """calls(("browser_snapshot", {}), ...) → one model reply with those tool calls."""
    return ChatResponse(tool_calls=[ToolCall(f"c{index}", name, arguments) for index, (name, arguments) in enumerate(pairs)],
                        prompt_tokens=100, output_tokens=10, duration_ms=5)


def finish(answer="Feito.", products=(), cart_changes=()) -> ChatResponse:
    return calls(("finish", {"answer": answer, "products": list(products), "cart_changes": list(cart_changes)}))


class ScriptedLLM:
    def __init__(self, *replies, context_tokens=16384, delay=0.0):
        self.replies, self.model, self.context_tokens, self.delay = list(replies), "fake", context_tokens, delay
        self.seen: list[list[dict]] = []
        self.closed = False

    async def chat(self, messages, tools):
        self.seen.append([dict(message) for message in messages])
        if self.delay:
            await asyncio.sleep(self.delay)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def aclose(self):
        self.closed = True


TOOL_NAMES = ("browser_navigate", "browser_snapshot", "browser_find", "browser_click", "browser_type", "cart_request_approval")


class FakeTools:
    """Stands in for BrowserTools; results maps a tool name to its ToolResult (or a callable)."""

    instances: list["FakeTools"] = []

    def __init__(self, command, allowed, *, env=None, startup_timeout=90, results=None):
        self.env, self.results = env, results or {}
        self.schemas = [{"type": "function", "function": {"name": name, "description": "", "parameters": {"type": "object"}}}
                        for name in TOOL_NAMES if name in allowed]
        self.called: list[tuple[str, dict]] = []
        self.entered = self.exited = False
        FakeTools.instances.append(self)

    async def __aenter__(self):
        self.entered = True
        return self

    async def __aexit__(self, *exc):
        self.exited = True

    async def call(self, name, arguments):
        self.called.append((name, arguments))
        result = self.results.get(name, ToolResult(True, f"{name} ok"))
        return result(arguments) if callable(result) else result


class RecordingEvents:
    def __init__(self):
        self.items: list[tuple] = []

    def stage(self, text):
        self.items.append(("stage", text))

    def ready(self, text):
        self.items.append(("ready", text))

    def tool_started(self, call_id, tool, arguments):
        self.items.append(("started", tool))

    def tool_finished(self, call_id, tool, *, ok, duration_ms, result, error):
        self.items.append(("finished", tool, ok))

    def message(self, role, **content):
        self.items.append(("message", role))

    def usage(self, tokens):
        self.items.append(("usage", tokens["totalTokens"]))

    def violation(self, code):
        self.items.append(("violation", code))
