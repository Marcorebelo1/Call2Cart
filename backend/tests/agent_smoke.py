"""Testa decisões reais do Qwen com ferramentas de leitura descobertas por MCP."""

import argparse
import asyncio
import logging

from agent.orchestrator import run
from tests.run_artifacts import record_run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Teste real do agente textual com MCP.")
    parser.add_argument("--search", metavar="PRODUTO", help="Pesquisa sem alterar o carrinho.")
    arguments = parser.parse_args()
    # Este pedido é o cenário de teste; as chamadas são escolhidas pelo modelo.
    request = (
        "Abre https://www.continente.pt/ e diz-me o título da página, "
        "se existe campo de pesquisa e se aparece um aviso de cookies."
    )
    if arguments.search:
        request = f"Procura {arguments.search} no Continente e mostra até duas opções com preço e link."
    logger = logging.getLogger("agent")
    with record_run("agent_smoke", logger, request=request, model="qwen3:8b",
                    search=bool(arguments.search)) as run_dir:
        # A mesma pasta segue até ao cliente e ao proxy para reunir todos os artefactos.
        asyncio.run(run(request, search=bool(arguments.search), artifacts_dir=run_dir))
