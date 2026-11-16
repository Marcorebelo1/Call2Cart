"""Servidor MCP Call2Cart: encaminha ferramentas para o Playwright MCP."""

import shutil
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport


def build_playwright_client(output_dir: Path, *, extra_args: tuple[str, ...] = (),
                            cli: Path | None = None,
                            package: str = "@playwright/mcp@0.0.85"):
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
