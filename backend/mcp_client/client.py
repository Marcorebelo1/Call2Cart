"""Open a task-scoped MCP session through the local Call2Cart proxy."""

import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Permite abrir e fechar a ligação com «async with».
@asynccontextmanager
async def connect() -> AsyncGenerator[ClientSession, None]:
    """Start the proxy and keep one initialized session open until the block ends."""
    backend_dir = Path(__file__).resolve().parents[1]
    
    # Usa o mesmo Python para iniciar o proxy a partir de backend/.
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.proxy"],
        cwd=str(backend_dir),
    )
    
    # Inicia o proxy e abre os canais de leitura e escrita.
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=60) as session:
            
            # Negocia o protocolo MCP antes de enviar pedidos.
            await session.initialize()
            # Disponibiliza a sessão; ao sair do bloco, os contextos fecham a ligação.
            yield session
