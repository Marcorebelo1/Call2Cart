"""Que modelos existem (models.toml) e como se constrói o agente de cada um."""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from agents.base import Agent, AgentError, AgentEvents
from agents.codex.agent import CodexAgent
from agents.llm.ollama import DEFAULT_URL, OllamaClient
from agents.local.agent import LocalAgent, LocalSettings
from agents.local.guardrails import Limits
from agents.settings import Settings
from mcp_server.launch import BACKEND, server_command


MODELS_FILE = BACKEND / "models.toml"
# The browser stays visible: you can watch what the agent does.
BROWSER_HEADED = True


@dataclass(frozen=True)
class ModelOption:
    id: str
    label: str
    kind: Literal["codex", "ollama"]
    model: str | None = None
    options: dict = field(default_factory=dict)

    def public(self) -> dict:
        return {"id": self.id, "label": self.label, "kind": self.kind}


CODEX = ModelOption("codex", "Codex", "codex")


def load_models(path: Path = MODELS_FILE) -> list[ModelOption]:
    with path.open("rb") as stream:
        entries = tomllib.load(stream).get("models", [])
    models = []
    for entry in entries:
        values = dict(entry)
        option = ModelOption(id=values.pop("id"), label=values.pop("label"), kind=values.pop("kind"),
                             model=values.pop("model", None), options=values)
        if option.kind not in {"codex", "ollama"} or (option.kind == "ollama" and not option.model):
            raise ValueError(f"Invalid model entry: {option.id}")
        models.append(option)
    if not models or len({model.id for model in models}) != len(models):
        raise ValueError("models.toml needs at least one model and unique ids")
    return models


def find_model(model_id: str | None, models: list[ModelOption]) -> ModelOption | None:
    if model_id is None:
        return models[0]
    return next((model for model in models if model.id == model_id), None)


def build_agent(option: ModelOption, settings: Settings, workspace: Path, events: AgentEvents) -> Agent:
    if option.kind == "codex":
        return CodexAgent(settings, workspace, events)
    options = option.options
    try:
        command = server_command(settings.browser(headed=BROWSER_HEADED), workspace / "detalhe" / "mcp")
    except FileNotFoundError:
        raise AgentError("configuration", "O Playwright MCP configurado não foi encontrado.") from None
    llm = OllamaClient(option.model, base_url=os.environ.get("CALL2CART_OLLAMA_URL", DEFAULT_URL),
                       context_tokens=options.get("context_tokens", 16384), think=options.get("think"),
                       temperature=options.get("temperature"), timeout=settings.task_timeout)
    limits = Limits(max_tool_calls=options.get("max_tool_calls", Limits.max_tool_calls))
    local = LocalSettings(limits=limits, startup_timeout=settings.startup_timeout, cancel_timeout=settings.cancel_timeout)
    return LocalAgent(option.id, llm, events, command, settings=local)
