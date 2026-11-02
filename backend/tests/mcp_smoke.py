import argparse
import asyncio
import logging
from pathlib import Path

from mcp_client import connect


logger = logging.getLogger("mcp_smoke")


async def main(url: str) -> None:
    # print("A ligar ao proxy Call2Cart...", flush=True)
    logger.info("A ligar ao proxy Call2Cart...")
    # Usa o cliente real e mantém a mesma sessão durante todo o teste.
    async with connect() as session:
       
        # print("Sessão MCP inicializada. A descobrir ferramentas...", flush=True)
        logger.info("Sessão MCP inicializada. A descobrir ferramentas...")
        # Pede as ferramentas disponibilizadas pelo proxy.
        tools = (await session.list_tools()).tools
        # print("Available tools:")
        logger.info("Available tools:")
        for tool in tools:
            # print(f"- {tool.name}: {tool.description or ''}")
            logger.info("- %s: %s", tool.name, tool.description or "")

        # Encontra as ferramentas na lista devolvida pelo servidor.
        navigate = next((tool for tool in tools if "navigate" in tool.name), None)
        snapshot = next((tool for tool in tools if "snapshot" in tool.name), None)
        if navigate is None or snapshot is None:
            raise SystemExit("Expected navigate and snapshot tools were not exposed.")

        # Abre uma página pública através de toda a cadeia MCP.
        # print(f"\nA navegar para {url}...", flush=True)
        logger.info("A navegar para %s...", url)
        result = await session.call_tool(navigate.name, {"url": url})
        # print(f"\nNavigation result (is_error={result.is_error}):")
        logger.info("Navigation result (is_error=%s):", result.is_error)
        for item in result.content:
            if hasattr(item, "text"):
                # print(item.text)
                logger.info("%s", item.text)
        # Uma resposta recebida também pode indicar falha da ferramenta.
        if result.is_error:
            raise SystemExit("Navigation tool returned an error.")

        # Lê a estrutura acessível da página aberta na mesma sessão.
        # print("\nA obter o snapshot da página...", flush=True)
        logger.info("A obter o snapshot da página...")
        result = await session.call_tool(snapshot.name, {})
        # print(f"\nSnapshot result (is_error={result.is_error}):")
        logger.info("Snapshot result (is_error=%s):", result.is_error)
        for item in result.content:
            if hasattr(item, "text"):
                # print(item.text)
                logger.info("%s", item.text)
        if result.is_error:
            raise SystemExit("Snapshot tool returned an error.")


if __name__ == "__main__":
    # Permite testar outro site sem criar scripts específicos de navegação.
    parser = argparse.ArgumentParser(description="Verifica navegação e leitura através do proxy MCP.")
    parser.add_argument("--url", default="https://example.com", help="Página pública a abrir.")
    arguments = parser.parse_args()

    # Acrescenta cada execução ao mesmo ficheiro, sem apagar resultados anteriores.
    log_path = Path(__file__).resolve().parent / "artifacts" / "mcp_smoke.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    try:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.addHandler(handler)
        # O handler grava cada mensagem logo que é recebida.
        logger.info("========== INÍCIO | URL: %s ==========", arguments.url)
        asyncio.run(main(arguments.url))
        logger.info("========== FIM | SUCESSO ==========")
    except (Exception, SystemExit, KeyboardInterrupt):
        # Guarda o erro completo, incluindo a origem da falha.
        logger.exception("========== FIM | ERRO OU INTERRUPÇÃO ==========")
        raise
    finally:
        # Fecha o ficheiro mesmo se o teste falhar ou for interrompido.
        logger.removeHandler(handler)
        handler.close()
