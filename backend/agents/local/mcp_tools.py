"""Cliente MCP do LocalAgent: as mesmas ferramentas do Call2Cart MCP Server que o Codex usa."""

import asyncio
import copy
import os
from contextlib import AsyncExitStack, suppress
from dataclasses import dataclass

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from approvals import APPROVAL_TRANSPORT_SECONDS
from mcp_server.launch import BACKEND


@dataclass
class ToolResult:
    ok: bool
    text: str


def inline_refs(schema: dict) -> dict:
    """Replace "$ref": "#/$defs/X" by the definition; small models handle flat schemas better."""
    definitions = schema.get("$defs", {})

    def resolve(node):
        if isinstance(node, dict):
            reference = node.get("$ref", "")
            if reference.startswith("#/$defs/") and reference[8:] in definitions:
                return resolve(copy.deepcopy(definitions[reference[8:]]))
            return {key: resolve(value) for key, value in node.items() if key != "$defs"}
        if isinstance(node, list):
            return [resolve(item) for item in node]
        return node

    return resolve(schema)


def as_llm_tool(tool) -> dict:
    return {"type": "function", "function": {"name": tool.name, "description": tool.description or "",
                                             "parameters": inline_refs(tool.input_schema or {"type": "object"})}}


def result_text(result) -> str:
    return "\n".join(getattr(part, "text", "") for part in result.content or [] if getattr(part, "type", "") == "text")


class BrowserTools:
    """Owns one MCP server process for one task; enter and exit in the same asyncio task."""

    def __init__(self, command: list[str], allowed: set[str], *, env: dict | None = None,
                 startup_timeout: float = 90, close_timeout: float = 15):
        self.command, self.allowed, self.env = command, allowed, env or {}
        self.startup_timeout, self.close_timeout = startup_timeout, close_timeout
        self.session: ClientSession | None = None
        self.schemas: list[dict] = []
        self.stack = AsyncExitStack()

    async def __aenter__(self):
        parameters = StdioServerParameters(command=self.command[0], args=self.command[1:], cwd=str(BACKEND),
                                           env={**os.environ, **self.env})
        errors = self.stack.enter_context(open(os.devnull, "w"))  # Browser diagnostics stay out of logs.
        try:
            # Time out the requests only: anyio scopes inside stdio_client must not sit inside asyncio.timeout.
            read, write = await self.stack.enter_async_context(stdio_client(parameters, errlog=errors))
            self.session = await self.stack.enter_async_context(ClientSession(read, write))
            await asyncio.wait_for(self.session.initialize(), self.startup_timeout)
            listed = await asyncio.wait_for(self.session.list_tools(), self.startup_timeout)
            self.schemas = [as_llm_tool(tool) for tool in listed.tools if tool.name in self.allowed]
        except BaseException:
            await self.stack.aclose()
            raise
        return self

    async def call(self, name: str, arguments: dict) -> ToolResult:
        result = await self.session.call_tool(name, arguments,
                                              read_timeout_seconds=APPROVAL_TRANSPORT_SECONDS + 10)
        return ToolResult(not result.is_error, result_text(result))

    async def __aexit__(self, *exc):
        try:
            if self.session:
                # Close the browser first so Chromium can flush the persistent profile.
                with suppress(Exception):
                    async with asyncio.timeout(self.close_timeout):
                        await self.session.call_tool("browser_close", {})
        finally:
            await self.stack.aclose()
