"""Servidor MCP Call2Cart: encaminha ferramentas para o Playwright MCP."""

import argparse
import shutil
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.server import create_proxy


def build_playwright_client(output_dir: Path, *, extra_args: tuple[str, ...] = (),
                            cli: Path | None = None,
                            package: str = "@playwright/mcp@latest"):
    # Localiza o executável usado para iniciar o Playwright MCP.
    command = shutil.which("node" if cli is not None else "npx")
    if command is None:
        raise RuntimeError("Node.js launcher was not found; install Node.js and reopen the terminal.")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Cliente interno: usa a pasta recebida do nosso cliente para esta execução.
    return Client(
        StdioTransport(
            command=command,
            args=([str(cli.resolve())] if cli is not None else ["-y", package])
                 + ["--output-dir", str(output_dir.resolve()), *extra_args],
            cwd=str(Path(__file__).resolve().parents[1]),
        ),
        name="Playwright MCP",
    )


def build_proxy(output_dir: Path):
    playwright = build_playwright_client(output_dir)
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
