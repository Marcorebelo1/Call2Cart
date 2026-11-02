import shutil
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.server import create_proxy

# Localiza o executável usado para iniciar o Playwright MCP.
npx = shutil.which("npx")
if npx is None:
    raise RuntimeError("npx was not found; install Node.js and reopen the terminal.")

# Cliente interno: comunica com o servidor MCP da Microsoft.
playwright = Client(
    StdioTransport(
        command=npx,
        # Executa o pacote oficial e define onde guardar os artefactos.
        args=["-y", "@playwright/mcp@latest", "--output-dir", str(Path(__file__).parents[1] / "tests" / "artifacts")],
        cwd=str(Path(__file__).parents[1]),
    ),
    name="Playwright MCP",
)
# Expõe as ferramentas remotas e encaminha as chamadas e os resultados.
proxy = create_proxy(playwright, name="Call2Cart MCP Proxy")


if __name__ == "__main__":
    # Recebe pedidos do nosso cliente por stdio, sem abrir uma porta HTTP.
    proxy.run(transport="stdio", show_banner=False)
