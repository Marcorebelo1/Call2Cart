"""O que qualquer agente oferece à sessão, seja um harness externo ou o nosso loop.

CodexAgent: the Codex app-server runs the loop; we configure and observe it.
LocalAgent: our own loop over an LLMClient, with our prompt and guardrails.
Both drive the same Call2Cart MCP server, so only the "brain" differs.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal, Protocol

from agents.results import ShoppingResult


class AgentError(Exception):
    """Failure with a stable code for the app and a Portuguese message for the user."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class AgentOutcome:
    status: Literal["completed", "interrupted"]
    result: ShoppingResult | None = None
    answer: str = ""


class AgentEvents(Protocol):
    """Callbacks the session gives an agent; every agent reports in these terms."""

    def stage(self, text: str) -> None: ...

    def ready(self, text: str) -> None: ...

    def tool_started(self, call_id: str, tool: str, arguments: dict | None) -> None: ...

    def tool_finished(self, call_id: str, tool: str, *, ok: bool, duration_ms: int | None,
                      result: str | None, error: str | None) -> None: ...

    def message(self, role: str, **content) -> None: ...

    def usage(self, tokens: dict) -> None: ...

    def violation(self, code: str) -> None: ...


class Agent(ABC):
    model: str
    metrics: dict
    closed: bool
    # Set by the session before execute: lets the MCP server reach the approval broker.
    approval_env: dict

    @abstractmethod
    async def execute(self, text: str) -> AgentOutcome: ...

    @abstractmethod
    async def interrupt(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...
