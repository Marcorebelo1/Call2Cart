"""Isolated Codex app-server configuration: one MCP server, no shell, no plugins."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from approvals import APPROVAL_TRANSPORT_SECONDS
from mcp_server.browser.profile import BROWSING_TOOLS, profile_directory


BACKEND = Path(__file__).resolve().parents[2]
# True: mostra o browser durante a navegação.
# False: executa em modo headless.
BROWSER_HEADED = True
SERVER = "call2cart"
EXCLUDED = {"browser_evaluate", "browser_run_code", "browser_run_code_unsafe"}
ISOLATION_CONFIG = {
    "features.shell_tool": False, "features.multi_agent": False, "features.apps": False,
    "features.hooks": False, "features.code_mode.enabled": False, "features.view_image": False,
    "features.js_repl": False, "features.computer_use": False, "features.browser_use": False,
    "web_search": "disabled", "skills.bundled.enabled": False, "skills.include_instructions": False,
    "plugins._default.enabled": False,
    "project_doc_max_bytes": 0, "model_provider": "openai", "forced_login_method": "chatgpt",
}
PUBLIC_TOOLS = sorted(BROWSING_TOOLS | {"cart_request_approval"})


class CodexError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Settings:
    startup_timeout: float = 90
    rpc_timeout: float = 90
    task_timeout: float = 900
    cancel_timeout: float = 15
    cleanup_timeout: float = 15
    playwright_cli: str | None = None
    browser_mode: str = "isolated"
    browser_profile_dir: str | None = None

    @classmethod
    def from_env(cls):
        values = {}
        for key in ("startup_timeout", "rpc_timeout", "task_timeout", "cancel_timeout", "cleanup_timeout"):
            value = float(os.environ.get(f"CALL2CART_CODEX_{key.upper()}", getattr(cls, key)))
            if not 0 < value < float("inf"):
                raise ValueError(f"Invalid Codex timeout: {key}")
            values[key] = value
        values["playwright_cli"] = os.environ.get("CALL2CART_PLAYWRIGHT_CLI") or None
        values["browser_mode"] = os.environ.get("CALL2CART_CODEX_BROWSER_MODE", "isolated")
        if values["browser_mode"] not in {"isolated", "persistent"}:
            raise ValueError("Invalid Codex browser mode")
        values["browser_profile_dir"] = os.environ.get("CALL2CART_CODEX_BROWSER_PROFILE_DIR") or None
        if values["browser_mode"] == "persistent":
            profile_directory(values["browser_profile_dir"])
        return cls(**values)


def restricted_config(output: Path, settings: Settings, inherited_servers: dict, inherited_plugins: dict | None = None,
                      browser_output: Path | None = None, approval_env: dict | None = None) -> dict:
    args = ["-m", "mcp_server.server", "--output-dir", str(output / "playwright"),
            "--navigation-timeout", str(settings.rpc_timeout)]
    if BROWSER_HEADED:
        args.append("--headed")
    if settings.browser_mode == "persistent":
        args += ["--browser-mode", "persistent", "--profile-dir", str(profile_directory(settings.browser_profile_dir))]
    if browser_output:
        args += ["--browser-output-dir", str(browser_output)]
    if settings.playwright_cli:
        cli = Path(settings.playwright_cli).resolve()
        if not cli.is_file():
            raise CodexError("configuration", "O Playwright MCP configurado não foi encontrado.")
        args += ["--playwright-cli", str(cli)]
    config = {f"mcp_servers.{name}.enabled": False for name in inherited_servers}
    config.update({f"plugins.{name}.enabled": False for name in (inherited_plugins or {}) if name != "_default"})
    config.update({
        "mcp_servers.call2cart": {"command": sys.executable, "args": args, "cwd": str(BACKEND),
                                 "startup_timeout_sec": settings.startup_timeout, "tool_timeout_sec": max(settings.rpc_timeout, APPROVAL_TRANSPORT_SECONDS),
                                 "enabled_tools": PUBLIC_TOOLS, "disabled_tools": sorted(EXCLUDED), "required": True},
        **ISOLATION_CONFIG,
    })
    if approval_env:
        config["mcp_servers.call2cart"]["env"] = approval_env
    if settings.browser_mode == "persistent":
        config["thread_unload_delay_secs"] = 0
    # A pre-existing entry with the same name must be replaced, not left disabled.
    config.pop("mcp_servers.call2cart.enabled", None)
    return config
