"""Timing, status and result size of each MCP tool call; never arguments or page contents."""

import asyncio
import json
import logging
from pathlib import Path
from time import perf_counter

from fastmcp.server.middleware import Middleware

from approvals import APPROVAL_TRANSPORT_SECONDS
from mcp_server.middleware.blocked import GuardBlocked


PROCESS_START = perf_counter()


class Metrics(Middleware):
    """Record timing, status and result size only, never tool arguments or page contents."""

    def __init__(self, path: Path, *, persistent: bool = False, navigation_timeout: float = 90):
        self.path = path
        self.persistent = persistent
        self.lock = asyncio.Lock()
        self.navigation_timeout = navigation_timeout
        self.write_failed = False

    def record(self, event: str, **data):
        row = {"event": event, "elapsed_ms": round((perf_counter() - PROCESS_START) * 1000, 3), **data}
        if self.write_failed:
            return
        try:
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row) + "\n")
        except OSError:
            self.write_failed = True
            logging.getLogger("call2cart.mcp").warning("Métricas MCP indisponíveis; chamadas mantêm o comportamento.")

    async def on_call_tool(self, context, call_next):
        async with self.lock:
            if (context.message.arguments or {}).get("filename") is not None:
                # Results saved to files never reach the agent, and may hold page data.
                from fastmcp.exceptions import ToolError
                raise ToolError("A gravação de conteúdo do browser em ficheiros está desativada. "
                                "Chama a ferramenta sem filename para receber o resultado.")
            start = perf_counter()
            status, size = "exception", None
            self.record("tool_started", name=context.message.name)
            try:
                timeout = APPROVAL_TRANSPORT_SECONDS if context.message.name == "cart_request_approval" else self.navigation_timeout
                async with asyncio.timeout(timeout):
                    result = await call_next(context)
                size = sum(len(getattr(item, "text", "") or "") for item in getattr(result, "content", None) or [])
                if self.persistent and result.is_error and any("Browser is already in use" in getattr(item, "text", "") for item in result.content):
                    from fastmcp.exceptions import ToolError
                    raise ToolError("O perfil do browser está ocupado. Fecha a outra instância e tenta novamente; não removas locks do Chromium.")
                status = "error" if result.is_error else "ok"
                return result
            except GuardBlocked as blocked:
                status = "blocked"
                self.record("guardrail", name=context.message.name, guard=blocked.guard, reason=blocked.reason)
                raise
            finally:
                self.record("tool", name=context.message.name, status=status, result_chars=size,
                            duration_ms=round((perf_counter() - start) * 1000, 3))

    async def on_list_tools(self, context, call_next):
        start = perf_counter()
        result = await call_next(context)
        self.record("tools_list", names=[tool.name for tool in result],
                    duration_ms=round((perf_counter() - start) * 1000, 3))
        return result
