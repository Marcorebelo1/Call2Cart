"""Erro comum das guardrails de código do servidor MCP."""

from fastmcp.exceptions import ToolError


class GuardBlocked(ToolError):
    """The call never reached the browser; the message tells the agent what to do instead."""

    def __init__(self, guard: str, reason: str, message: str):
        super().__init__(message)
        self.guard, self.reason = guard, reason
