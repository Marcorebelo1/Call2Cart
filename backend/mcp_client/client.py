"""Open a task-scoped MCP session through the local Call2Cart proxy."""

import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Permite abrir e fechar a ligação com «async with».
@asynccontextmanager
async def connect(*, output_dir: Path | None = None) -> AsyncGenerator[ClientSession, None]:
    """Start the proxy and keep one initialized session open until the block ends."""
    backend_dir = Path(__file__).resolve().parents[1]
    args = ["-m", "mcp_server.proxy"]
    if output_dir is not None:
        # Encaminha a pasta desta execução sem alterar variáveis globais do processo.z<
        output_dir.mkdir(parents=True, exist_ok=True)
        args.extend(["--output-dir", str(output_dir.resolve())])
    
    # Usa o mesmo Python para iniciar o proxy a partir de backend/.
    parameters = StdioServerParameters(
        command=sys.executable,
        args=args,
        cwd=str(backend_dir),
    )
    
    # Inicia o proxy e abre os canais de leitura e escrita.
    # Guarda também os diagnósticos do processo proxy quando existe pasta de execução.
    error_output = ((output_dir / "mcp-stderr.log").open("a", encoding="utf-8")
                    if output_dir is not None else nullcontext(sys.stderr))
    with error_output as errlog:
        async with stdio_client(parameters, errlog=errlog) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=60) as session:
                # Negocia o protocolo MCP antes de enviar pedidos.
                await session.initialize()
                # Ao sair do bloco, fecha a sessão, o transporte e o ficheiro de diagnóstico.
                yield session
