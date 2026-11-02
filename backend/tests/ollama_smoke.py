"""Verifica uma chamada de ferramenta e a resposta final do Qwen3 local."""

import json
import logging
import re
from time import perf_counter

from llm.ollama_client import chat
from tests.run_artifacts import record_run


logger = logging.getLogger("ollama_smoke")

# Este esquema explica ao modelo o nome, a finalidade e os argumentos da ferramenta.
TOOLS = [{
    "type": "function",
    "function": {
        "name": "add_numbers",
        "description": "Soma dois números inteiros e devolve o resultado exato.",
        "parameters": {
            "type": "object",
            "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
            "required": ["a", "b"],
            "additionalProperties": False,
        },
    },
}]


def add_numbers(a: int, b: int) -> int:
    # A execução acontece no Python, depois de validarmos a proposta do modelo.
    return a + b


def main() -> None:
    messages = [
        {"role": "system", "content": "Responde em português. Usa a ferramenta para calcular somas. Após receber o resultado, responde com uma frase curta incluindo o valor."},
        {"role": "user", "content": "Usa add_numbers para somar 137 e 286."},
    ]
    logger.info("Pedido: %s", messages[-1]["content"])
    started = perf_counter()
    response = chat(messages, TOOLS)
    logger.info("Primeira chamada: %.2f s", perf_counter() - started)
    assistant = response["message"]
    logger.info("Proposta do modelo: %s", json.dumps(assistant, ensure_ascii=False))

    # Uma resposta textual com a soma não basta: queremos uma chamada estruturada.
    calls = assistant.get("tool_calls", [])
    if len(calls) != 1:
        raise RuntimeError("Esperava exatamente uma chamada de ferramenta.")
    function = calls[0]["function"]
    arguments = function.get("arguments")
    if function.get("name") != "add_numbers" or not isinstance(arguments, dict):
        raise RuntimeError("O modelo propôs uma ferramenta ou argumentos inválidos.")
    if set(arguments) != {"a", "b"} or any(type(value) is not int for value in arguments.values()):
        raise RuntimeError("A ferramenta exige apenas dois argumentos inteiros: a e b.")
    if sorted(arguments.values()) != [137, 286]:
        raise RuntimeError("O modelo alterou os números pedidos.")

    result = add_numbers(**arguments)
    logger.info("Resultado executado pelo Python: %s", result)
    # Preserva a chamada do assistente e acrescenta a resposta da ferramenta ao histórico.
    messages.append(assistant)
    messages.append({"role": "tool", "tool_name": "add_numbers", "content": str(result)})

    started = perf_counter()
    final = chat(messages, TOOLS)["message"]
    logger.info("Segunda chamada: %.2f s", perf_counter() - started)
    logger.info("Resposta final: %s", final.get("content", ""))
    # O teste falha se o modelo repetir a ferramenta ou omitir o resultado esperado.
    if final.get("tool_calls") or not re.search(r"\b423\b", final.get("content", "")):
        raise RuntimeError("O modelo não terminou com uma resposta contendo o resultado correto.")


if __name__ == "__main__":
    # O teste sem browser também tem uma pasta independente para cada execução.
    with record_run("ollama_smoke", logger, model="qwen3:8b", think=False):
        main()
