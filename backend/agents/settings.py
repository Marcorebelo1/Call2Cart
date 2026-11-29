"""Tempos limite e browser de uma tarefa, comuns aos dois agentes, lidos do .env."""

import os
from dataclasses import dataclass

from mcp_server.browser.profile import profile_directory
from mcp_server.launch import BrowserLaunch


TIMEOUTS = ("startup_timeout", "rpc_timeout", "task_timeout", "cancel_timeout", "cleanup_timeout")


def env(name: str, default=None):
    # CALL2CART_CODEX_* names predate the local agent; they still work.
    return os.environ.get(f"CALL2CART_{name}") or os.environ.get(f"CALL2CART_CODEX_{name}") or default


@dataclass(frozen=True)
class Settings:
    startup_timeout: float = 90
    rpc_timeout: float = 90       # Each protocol request and each browser navigation.
    task_timeout: float = 900     # Whole task, not counting the time a human takes to approve.
    cancel_timeout: float = 15
    cleanup_timeout: float = 15
    playwright_cli: str | None = None
    browser_mode: str = "isolated"
    browser_profile_dir: str | None = None

    @classmethod
    def from_env(cls):
        values = {}
        for key in TIMEOUTS:
            value = float(env(key.upper(), getattr(cls, key)))
            if not 0 < value < float("inf"):
                raise ValueError(f"Invalid timeout: {key}")
            values[key] = value
        values["playwright_cli"] = os.environ.get("CALL2CART_PLAYWRIGHT_CLI") or None
        values["browser_mode"] = env("BROWSER_MODE", "isolated")
        if values["browser_mode"] not in {"isolated", "persistent"}:
            raise ValueError("Invalid browser mode")
        values["browser_profile_dir"] = env("BROWSER_PROFILE_DIR")
        if values["browser_mode"] == "persistent":
            profile_directory(values["browser_profile_dir"])
        return cls(**values)

    def browser(self, *, headed: bool) -> BrowserLaunch:
        return BrowserLaunch(mode=self.browser_mode, profile_dir=self.browser_profile_dir,
                             playwright_cli=self.playwright_cli, headed=headed,
                             navigation_timeout=self.rpc_timeout)
