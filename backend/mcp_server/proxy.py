"""Servidor MCP Call2Cart: encaminha ferramentas para o Playwright MCP."""

import argparse
import shutil
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.server import create_proxy


def build_proxy(output_dir: Path):
    # Localiza o executável usado para iniciar o Playwright MCP.
    npx = shutil.which("npx")
    if npx is None:
        raise RuntimeError("npx was not found; install Node.js and reopen the terminal.")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Cliente interno: usa a pasta recebida do nosso cliente para esta execução.
    playwright = Client(
        StdioTransport(
            command=npx,
            args=["-y", "@playwright/mcp@latest", "--output-dir", str(output_dir.resolve())],
            cwd=str(Path(__file__).resolve().parents[1]),
        ),
        name="Playwright MCP",
    )
    # O FastMCP encaminha descoberta, chamadas e resultados sem duplicar ferramentas.
    return create_proxy(playwright, name="Call2Cart MCP Proxy")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Proxy MCP local do Call2Cart.")
    parser.add_argument("--output-dir", type=Path, help="Pasta dos artefactos Playwright desta execução.")
    arguments = parser.parse_args()
    output_dir = arguments.output_dir
    if output_dir is None:
        # Também isola artefactos quando o proxy é iniciado diretamente.
        # Hora local e hífen no lugar de ':', para nomes compatíveis com Windows.
        run_id = f"{datetime.now(timezone.utc).astimezone():%d_%m_%Y_%H-%M-%S}_proxy_{uuid4().hex[:8]}"
        output_dir = Path(__file__).resolve().parents[1] / "tests" / "artifacts" / run_id / "debug" / "playwright"
    # Recebe pedidos por stdio, sem abrir uma porta HTTP.
    build_proxy(output_dir).run(transport="stdio", show_banner=False)
