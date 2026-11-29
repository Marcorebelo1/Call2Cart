"""Como lançar o Call2Cart MCP Server; o mesmo comando para qualquer agente."""

import sys
from dataclasses import dataclass
from pathlib import Path

from mcp_server.browser.profile import profile_directory


BACKEND = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class BrowserLaunch:
    mode: str = "isolated"
    profile_dir: str | None = None
    playwright_cli: str | None = None
    headed: bool = True
    navigation_timeout: float = 90


def server_command(launch: BrowserLaunch, output_dir: Path, browser_output: Path | None = None) -> list[str]:
    """[python, -m, mcp_server.server, ...]; raises FileNotFoundError for a missing Playwright CLI."""
    args = ["-m", "mcp_server.server", "--output-dir", str(output_dir), "--navigation-timeout", str(launch.navigation_timeout)]
    if launch.headed:
        args.append("--headed")
    if launch.mode == "persistent":
        args += ["--browser-mode", "persistent", "--profile-dir", str(profile_directory(launch.profile_dir))]
    if browser_output:
        args += ["--browser-output-dir", str(browser_output)]
    if launch.playwright_cli:
        cli = Path(launch.playwright_cli).resolve()
        if not cli.is_file():
            raise FileNotFoundError("Playwright MCP CLI not found")
        args += ["--playwright-cli", str(cli)]
    return [sys.executable, *args]
