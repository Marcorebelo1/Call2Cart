"""Call2Cart MCP Server: proxy stdio independente, com aprovação de carrinho."""

import argparse
import asyncio
import json
import logging
from pathlib import Path
from contextlib import nullcontext
from time import perf_counter
from tempfile import TemporaryDirectory

PROCESS_START = perf_counter()

from fastmcp.server import create_proxy
from fastmcp.server.middleware import Middleware
from fastmcp.server.transforms import Visibility

from mcp_server.proxy import build_playwright_client
from mcp_server.browser_profile import BROWSING_TOOLS, browser_arguments, prepare_profile_directory, profile_directory
from mcp_server.cart_approval import approval_server
from approvals import APPROVAL_TRANSPORT_SECONDS


EXCLUDED_TOOLS = {"browser_evaluate", "browser_run_code", "browser_run_code_unsafe"}


class Metrics(Middleware):
    """Record timing and status only, never tool arguments or page contents."""

    def __init__(self, path: Path, *, persistent: bool = False, navigation_timeout: float = 90):
        self.path = path
        self.persistent = persistent
        self.lock = asyncio.Lock()
        self.navigation_timeout = navigation_timeout
        self.write_failed = False

    def record(self, event: str, **data):
        row = {"event": event, "elapsed_ms": round((perf_counter() - PROCESS_START) * 1000, 3), **data}
        if self.write_failed:
            return
        try:
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row) + "\n")
        except OSError:
            self.write_failed = True
            logging.getLogger("call2cart.mcp").warning("Métricas MCP indisponíveis; chamadas mantêm o comportamento.")

    async def on_call_tool(self, context, call_next):
        async with self.lock:
            if self.persistent and (context.message.arguments or {}).get("filename") is not None:
                from fastmcp.exceptions import ToolError
                raise ToolError("A gravação de conteúdo do browser em ficheiros está desativada neste modo.")
            start = perf_counter()
            status = "exception"
            self.record("tool_started", name=context.message.name)
            try:
                timeout = APPROVAL_TRANSPORT_SECONDS if context.message.name == "cart_request_approval" else self.navigation_timeout
                async with asyncio.timeout(timeout):
                    result = await call_next(context)
                if self.persistent and result.is_error and any("Browser is already in use" in getattr(item, "text", "") for item in result.content):
                    from fastmcp.exceptions import ToolError
                    raise ToolError("O perfil do browser está ocupado. Fecha a outra instância e tenta novamente; não removas locks do Chromium.")
                status = "error" if result.is_error else "ok"
                return result
            finally:
                self.record("tool", name=context.message.name, status=status,
                            duration_ms=round((perf_counter() - start) * 1000, 3))

    async def on_list_tools(self, context, call_next):
        start = perf_counter()
        result = await call_next(context)
        self.record("tools_list", names=[tool.name for tool in result],
                    duration_ms=round((perf_counter() - start) * 1000, 3))
        return result


async def main(output_dir: Path, cli: Path | None, package: str, *, mode: str = "isolated",
               profile_dir: Path | None = None, headed: bool = False, browser_output_dir: Path | None = None,
               navigation_timeout: float = 90):
    output_dir.mkdir(parents=True, exist_ok=True)
    if mode == "persistent":
        prepare_profile_directory(profile_directory(profile_dir))
    metrics = Metrics(output_dir / "metrics.jsonl", persistent=mode == "persistent", navigation_timeout=navigation_timeout)
    metrics.record("imports_complete", browser_mode=mode)
    private_output = TemporaryDirectory(prefix="call2cart-browser-") if browser_output_dir is None else None
    browser_output = browser_output_dir or (Path(private_output.name) if private_output else output_dir)
    client = build_playwright_client(
        browser_output, cli=cli, package=package,
        extra_args=browser_arguments(mode, profile_dir, headed=headed),
    )
    start = perf_counter()
    # An already connected Client preserves the upstream session for this process.
    # One client connection owns the browser; tool calls are serialized.
    try:
        async with client:
            metrics.record("playwright_mcp_connected", duration_ms=round((perf_counter() - start) * 1000, 3))
            proxy = create_proxy(client, name="Call2Cart MCP Server")
            proxy.mount(approval_server())
            proxy.add_transform(Visibility(False, names=EXCLUDED_TOOLS, components={"tool"}))
            if mode == "persistent":
                proxy.add_transform(Visibility(False, components={"tool"}))
                proxy.add_transform(Visibility(True, names=BROWSING_TOOLS | {"cart_request_approval"}, components={"tool"}))
            proxy.add_middleware(metrics)
            metrics.record("proxy_starting")
            try:
                await proxy.run_async(transport="stdio", show_banner=False)
            finally:
                if mode == "persistent":
                    try:
                        async with asyncio.timeout(10):
                            await client.call_tool("browser_close", {})
                        metrics.record("browser_closed")
                    except Exception:
                        metrics.record("browser_close_failed")
    finally:
        await client.close()
        if private_output:
            private_output.cleanup()
        metrics.record("proxy_stopped")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--playwright-cli", type=Path, help="Optional existing official cli.js (no npm lookup).")
    parser.add_argument("--playwright-package", default="@playwright/mcp@0.0.85")
    parser.add_argument("--browser-mode", choices=("isolated", "persistent"), default="isolated")
    parser.add_argument("--profile-dir", type=Path)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--browser-output-dir", type=Path)
    parser.add_argument("--navigation-timeout", type=float, default=90)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="call2cart-mcp-") if args.output_dir is None else nullcontext(None) as scratch:
        output = args.output_dir or Path(scratch)
        asyncio.run(main(output.resolve(), args.playwright_cli, args.playwright_package,
                         mode=args.browser_mode, profile_dir=args.profile_dir, headed=args.headed,
                         browser_output_dir=args.browser_output_dir, navigation_timeout=args.navigation_timeout))
