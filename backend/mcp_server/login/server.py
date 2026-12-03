"""Ponto de entrada do servidor MCP de login: python -m mcp_server.login.server.

Same proxy and guards as the shopping server (checkout, cart, control hints),
always on the persistent profile, plus the login tools and the CAPTCHA guard.
Playwright gets the "testing" capability for browser_verify_value, which only
login_fill uses: the model sees the browsing tools and the two login tools.
"""

import argparse
import asyncio
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from fastmcp.server import create_proxy
from fastmcp.server.transforms import Visibility

from mcp_server.browser.profile import BROWSING_TOOLS, browser_arguments, prepare_profile_directory, profile_directory
from mcp_server.login.captcha_guard import CaptchaGuard
from mcp_server.login.tools import login_server
from mcp_server.middleware.cart_guard import CartGuard
from mcp_server.middleware.checkout_guard import CheckoutGuard
from mcp_server.middleware.control_hints import ControlHints
from mcp_server.proxy import build_playwright_client


LOGIN_TOOLS = {"login_fill", "login_ask_person"}
PUBLIC_TOOLS = BROWSING_TOOLS | LOGIN_TOOLS


def playwright_arguments(profile_dir: Path | None, *, headed: bool) -> tuple[str, ...]:
    return (*browser_arguments("persistent", profile_dir, headed=headed), "--caps", "testing")


async def main(store_url: str, browser_output: Path, cli: Path | None, package: str, *,
               profile_dir: Path | None = None, headed: bool = True):
    prepare_profile_directory(profile_directory(profile_dir))
    client = build_playwright_client(browser_output, cli=cli, package=package,
                                     extra_args=playwright_arguments(profile_dir, headed=headed))
    try:
        async with client:
            proxy = create_proxy(client, name="Call2Cart Login MCP Server")
            proxy.mount(login_server(client, store_url))
            proxy.add_transform(Visibility(False, components={"tool"}))
            proxy.add_transform(Visibility(True, names=PUBLIC_TOOLS, components={"tool"}))
            proxy.add_middleware(CheckoutGuard())
            proxy.add_middleware(CartGuard(client))
            proxy.add_middleware(CaptchaGuard())
            proxy.add_middleware(ControlHints(client))  # Innermost: the guards read the hints too.
            try:
                await proxy.run_async(transport="stdio", show_banner=False)
            finally:
                try:
                    async with asyncio.timeout(10):
                        await client.call_tool("browser_close", {})
                except Exception:
                    pass
    finally:
        await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store-url", required=True)
    parser.add_argument("--browser-output-dir", type=Path)
    parser.add_argument("--playwright-cli", type=Path)
    parser.add_argument("--playwright-package", default="@playwright/mcp@0.0.85")
    parser.add_argument("--profile-dir", type=Path)
    parser.add_argument("--headless", action="store_true", help="Only for automated tests: no window on the PC.")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="call2cart-login-") if args.browser_output_dir is None else nullcontext(None) as scratch:
        output = args.browser_output_dir or Path(scratch)
        asyncio.run(main(args.store_url, output.resolve(), args.playwright_cli, args.playwright_package,
                         profile_dir=args.profile_dir, headed=not args.headless))
