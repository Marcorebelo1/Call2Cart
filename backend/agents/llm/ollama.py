"""Cliente Ollama local: /api/chat com chamada nativa de ferramentas."""

import re
from time import perf_counter
from uuid import uuid4

import httpx

from agents.llm.client import ChatResponse, LLMError, ToolCall


DEFAULT_URL = "http://127.0.0.1:11434"


class OllamaClient:
    def __init__(self, model: str, *, base_url: str = DEFAULT_URL, context_tokens: int = 16384,
                 temperature: float | None = None, think: bool | str | None = None,
                 keep_alive: str = "15m", timeout: float = 600):
        self.model, self.context_tokens = model, context_tokens
        self.think, self.keep_alive = think, keep_alive
        self.options = {"num_ctx": context_tokens}
        if temperature is not None:
            self.options["temperature"] = temperature
        # trust_env=False: never route the local model through a proxy.
        self.http = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(timeout, connect=5), trust_env=False)

    def body(self, messages: list[dict], tools: list[dict]) -> dict:
        body = {"model": self.model, "messages": [to_ollama(message) for message in messages], "tools": tools,
                "stream": False, "options": self.options, "keep_alive": self.keep_alive}
        if self.think is not None:
            body["think"] = self.think
        return body

    async def chat(self, messages: list[dict], tools: list[dict]) -> ChatResponse:
        start = perf_counter()
        try:
            response = await self.http.post("/api/chat", json=self.body(messages, tools))
        except httpx.ConnectError:
            raise LLMError("ollama_unavailable", "O Ollama não está a correr no PC.") from None
        except httpx.TimeoutException:
            raise LLMError("model_timeout", "O modelo local não respondeu dentro do tempo disponível.") from None
        except httpx.HTTPError:
            raise LLMError("ollama_error", "A ligação ao Ollama falhou.") from None
        if response.status_code == 404:
            raise LLMError("model_not_found", f"O modelo {self.model} não está instalado no Ollama.")
        if response.status_code >= 400:
            detail = response.text[:1000]
            # Ollama answers 500 when it cannot parse the model's own tool-call output.
            code = "malformed_output" if re.search(r"syntax error|pars(e|ing)|unmarshal|invalid character", detail, re.I) else "ollama_error"
            raise LLMError(code, "O Ollama recusou o pedido ao modelo.", detail)
        try:
            data = response.json()
            return from_ollama(data, round((perf_counter() - start) * 1000))
        except (ValueError, KeyError, TypeError):
            raise LLMError("ollama_error", "O Ollama devolveu uma resposta inválida.") from None

    async def aclose(self):
        await self.http.aclose()


def to_ollama(message: dict) -> dict:
    result = {"role": message["role"], "content": message.get("content") or ""}
    if message.get("tool_calls"):
        result["tool_calls"] = [{"function": {"name": call.name, "arguments": call.arguments}}
                                for call in message["tool_calls"]]
    if message["role"] == "tool":
        result["tool_name"] = message["tool_name"]
    return result


def from_ollama(data: dict, duration_ms: int) -> ChatResponse:
    message = data["message"]
    calls = []
    for call in message.get("tool_calls") or []:
        function = call["function"]
        arguments = function.get("arguments")
        # A malformed call is kept, so the guardrails can tell the model what went wrong.
        calls.append(ToolCall(call.get("id") or uuid4().hex[:12], str(function.get("name", "")),
                              arguments if isinstance(arguments, dict) else {"_invalid": arguments}))
    return ChatResponse(content=message.get("content") or "", thinking=message.get("thinking") or "",
                        tool_calls=calls, prompt_tokens=data.get("prompt_eval_count") or 0,
                        output_tokens=data.get("eval_count") or 0, duration_ms=duration_ms)
