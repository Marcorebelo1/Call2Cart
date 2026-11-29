"""Interface mínima para falar com um modelo de linguagem com ferramentas.

Messages use one neutral shape (role/content/tool_calls), close to the OpenAI
and Ollama chat formats; each client converts it to its provider.
"""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class ChatResponse:
    content: str = ""
    thinking: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    prompt_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0


class LLMError(Exception):
    def __init__(self, code: str, message: str, detail: str = ""):
        super().__init__(message)
        # Provider's own error text: for the detailed log only, never the app.
        self.code, self.detail = code, detail


class LLMClient(Protocol):
    model: str
    context_tokens: int

    async def chat(self, messages: list[dict], tools: list[dict]) -> ChatResponse: ...

    async def aclose(self) -> None: ...
