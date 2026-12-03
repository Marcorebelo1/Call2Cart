"""Configuração do login (backend/login.toml), separada de models.toml."""

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

from mcp_server.launch import BACKEND


LOGIN_FILE = BACKEND / "login.toml"


@dataclass(frozen=True)
class LoginConfig:
    model: str = "qwen3.5:9b-q4_K_M"
    context_tokens: int = 65536
    think: bool | str | None = True
    temperature: float | None = None
    max_tool_calls: int = 60
    task_timeout: float = 900
    person_timeout: float = 300


def load_config(path: Path = LOGIN_FILE) -> LoginConfig:
    with path.open("rb") as stream:
        values = tomllib.load(stream)
    known = {field.name for field in fields(LoginConfig)}
    unknown = set(values) - known
    if unknown:
        raise ValueError(f"Unknown login.toml keys: {', '.join(sorted(unknown))}")
    config = LoginConfig(**values)
    if not config.model or config.max_tool_calls < 1 or config.task_timeout <= 0 or config.person_timeout <= 0:
        raise ValueError("Invalid login.toml values")
    return config
