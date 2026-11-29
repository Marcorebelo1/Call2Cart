"""CodexAgent: o harness externo. O Codex corre o loop; nós configuramos e observamos."""

from pathlib import Path

from agents.base import Agent, AgentEvents, AgentOutcome
from agents.codex.app_server import AppServer
from agents.codex.config import CodexError
from agents.codex.events import CodexEvents
from agents.results import decode_result
from agents.settings import Settings


class CodexAgent(Agent):
    model = "codex"

    def __init__(self, settings: Settings, workspace: Path, events: AgentEvents, command: list[str] | None = None):
        self.translator = CodexEvents(events)
        self.app = AppServer(settings, workspace, self.translator, command=command)
        self.approval_env: dict = {}

    @property
    def metrics(self) -> dict:
        return {"agent": "codex", **self.app.metrics}

    @property
    def closed(self) -> bool:
        return self.app.closed

    async def execute(self, text: str) -> AgentOutcome:
        self.app.approval_env = self.approval_env
        if await self.app.execute(text) == "interrupted":
            return AgentOutcome("interrupted")
        answer = self.translator.answer
        if not answer.strip():
            raise CodexError("missing_answer", "O Codex terminou sem uma resposta final.")
        try:
            result = decode_result(answer)
        except ValueError:
            raise CodexError("invalid_result", "O agente não devolveu um resultado válido para o resumo.") from None
        return AgentOutcome("completed", result, result.answer if result else answer)

    async def interrupt(self):
        await self.app.interrupt()

    async def close(self):
        await self.app.close()
