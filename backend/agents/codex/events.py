"""Tradução das notificações do Codex app-server para os eventos comuns dos agentes."""

from agents.base import AgentEvents
from agents.codex.config import SERVER


STAGES = {"integration/starting": "A iniciar Codex app-server",
          "integration/processStarted": "Processo Codex iniciado",
          "integration/initialized": "Protocolo Codex inicializado",
          "integration/ready": "Catálogo MCP disponível",
          "integration/turnStarted": "Execução iniciada",
          "integration/interruptRequested": "Interrupção solicitada ao Codex",
          "integration/closing": "A encerrar os recursos do Codex e MCP",
          "integration/closed": "Recursos do Codex e MCP encerrados"}


def result_text(result) -> str | None:
    if not isinstance(result, dict):
        return None
    parts = [part.get("text") for part in result.get("content", []) if isinstance(part, dict) and part.get("type") == "text"]
    return "\n".join(part for part in parts if isinstance(part, str))


class CodexEvents:
    """Callable given to AppServer; keeps the final answer and forwards everything else."""

    def __init__(self, events: AgentEvents):
        self.events = events
        self.seen: set = set()
        self.answer = ""
        self.arguments: dict = {}

    def once(self, key) -> bool:
        if key in self.seen:
            return False
        self.seen.add(key)
        return True

    def __call__(self, method: str, params: dict):
        if method in STAGES and self.once(method):
            self.events.stage(STAGES[method])
            if method == "integration/ready":
                self.events.ready("Ligação ao Codex estabelecida.")
        if method == "integration/approvalDenied" and self.once(method):
            self.events.violation("unsupported_approval")
        if method == "thread/tokenUsage/updated":
            self.events.usage(params.get("tokenUsage", {}).get("total", {}))
            return
        item = params.get("item", {})
        identity = item.get("id")
        if not identity or method not in {"item/started", "item/completed"} or not self.once((method, identity)):
            return
        if method == "item/completed" and item.get("type") in {"reasoning", "agentMessage"}:
            self.events.message("codex", item={key: value for key, value in item.items() if key != "id"})
        if item.get("type") == "agentMessage":
            # Only the final answer is public; never relay reasoning/commentary.
            if method == "item/completed" and item.get("phase") == "final_answer":
                self.answer = item.get("text", "")[:200000]
            return
        if item.get("type") != "mcpToolCall":
            return
        if item.get("server") != SERVER:
            self.events.violation("unexpected_tool")
            return
        tool = item.get("tool", "")
        arguments = self.arguments.setdefault(identity, item.get("arguments"))
        if method == "item/started":
            self.events.tool_started(identity, tool, arguments)
            return
        failed = item.get("status") != "completed" or bool(item.get("error"))
        error = item["error"].get("message") if isinstance(item.get("error"), dict) else None
        text = (error or "") + (result_text(item.get("result")) or "")
        if failed and "Bloqueado pelo Call2Cart" in text:
            self.events.violation("unapproved_cart_action" if "sem aprovação" in text else "checkout_blocked")
        self.events.tool_finished(identity, tool, ok=not failed, duration_ms=item.get("durationMs"),
                                  result=result_text(item.get("result")), error=error)
