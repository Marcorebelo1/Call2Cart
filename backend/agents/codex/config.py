"""Isolated Codex app-server configuration: one MCP server, no shell, no plugins."""

from pathlib import Path

from agents.base import AgentError
from agents.settings import Settings
from approvals import APPROVAL_TRANSPORT_SECONDS
from mcp_server.browser.profile import BROWSING_TOOLS
from mcp_server.launch import BACKEND, server_command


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


class CodexError(AgentError):
    pass


def restricted_config(output: Path, settings: Settings, inherited_servers: dict, inherited_plugins: dict | None = None,
                      browser_output: Path | None = None, approval_env: dict | None = None) -> dict:
    try:
        command, *args = server_command(settings.browser(headed=BROWSER_HEADED), output / "playwright", browser_output)
    except FileNotFoundError:
        raise CodexError("configuration", "O Playwright MCP configurado não foi encontrado.") from None
    config = {f"mcp_servers.{name}.enabled": False for name in inherited_servers}
    config.update({f"plugins.{name}.enabled": False for name in (inherited_plugins or {}) if name != "_default"})
    config.update({
        "mcp_servers.call2cart": {"command": command, "args": args, "cwd": str(BACKEND),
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
