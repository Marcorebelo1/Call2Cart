"""Pedidos simples ao Ollama local, sem dependências adicionais."""

import json
from typing import Any
from urllib.request import Request, urlopen


def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]], *,
         response_schema: dict[str, Any] | None = None) -> dict[str, Any]:
    # Envia o histórico e as descrições das ferramentas; o modelo não as executa.
    payload = {
        "model": "qwen3:8b",
        "messages": messages,
        "tools": tools,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_predict": 1024, "num_ctx": 8192},
    }
    if response_schema is not None:
        payload["format"] = response_schema
    request = Request(
        "http://127.0.0.1:11434/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    # Espera pela resposta completa, com um limite por pedido.
    with urlopen(request, timeout=180) as response:
        result = json.load(response)
    if result.get("error"):
        raise RuntimeError(f"Ollama: {result['error']}")
    if not result.get("done") or result.get("done_reason") == "length":
        raise RuntimeError("O Ollama não terminou a resposta dentro do limite de geração.")
    return result
