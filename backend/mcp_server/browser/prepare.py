"""Open the dedicated persistent profile visibly; credentials stay in the browser."""

import argparse
import asyncio
import os
import sys
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_server.browser.profile import ProfileBusy, ProfileLease, profile_directory


async def prepare(directory: Path, cli: str | None, url: str):
    with ProfileLease(directory), TemporaryDirectory(prefix="call2cart-preparation-") as temporary:
        output = Path(temporary)
        args = ["-m", "mcp_server.server", "--browser-mode", "persistent", "--profile-dir", str(directory),
                "--headed", "--output-dir", str(output / "metrics"), "--browser-output-dir", str(output / "browser")]
        if cli:
            args += ["--playwright-cli", cli]
        parameters = StdioServerParameters(command=sys.executable, args=args, cwd=str(Path(__file__).resolve().parents[2]))
        with open(os.devnull, "w") as errors:
            async with stdio_client(parameters, errlog=errors) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    try:
                        result = await session.call_tool("browser_navigate", {"url": url})
                        if result.is_error:
                            raise RuntimeError("Não foi possível abrir a página; o perfil pode estar ocupado noutro browser.")
                        # Do not print or inspect page content, before or after manual login.
                        print("Browser aberto. Faz o login manualmente nessa janela. Não envies credenciais para este terminal ou para o Codex.", flush=True)
                        await asyncio.to_thread(input, "Quando terminares, prime Enter aqui para fechar e guardar o perfil: ")
                    finally:
                        with suppress(Exception):
                            async with asyncio.timeout(15):
                                await session.call_tool("browser_close", {})
    print("Browser e MCP encerrados. Perfil mantido; a autenticação não foi inspecionada.", flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile-dir", default=os.environ.get("CALL2CART_CODEX_BROWSER_PROFILE_DIR"))
    parser.add_argument("--playwright-cli", default=os.environ.get("CALL2CART_PLAYWRIGHT_CLI"))
    parser.add_argument("--url", default="https://www.continente.pt/")
    args = parser.parse_args()
    try:
        asyncio.run(prepare(profile_directory(args.profile_dir), args.playwright_cli, args.url))
    except ProfileBusy as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("Preparação interrompida. O perfil não foi eliminado.")
    except Exception:
        print("Não foi possível concluir a preparação. Verifica a configuração e se o perfil está ocupado.", file=sys.stderr)
        sys.exit(1)
