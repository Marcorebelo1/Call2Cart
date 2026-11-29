"""Registo local de cada sessão: um resumo legível e o detalhe completo para diagnóstico.

logs/AAAA-MM-DD/HH-MM-SS_id/
  resumo.md            what the agent did, one line per step, plus the result
  detalhe/sessao.json  model, parameters, timings, tokens, guardrails, outcome
  detalhe/passos.jsonl every stage, tool call (arguments, result, timing) and approval
  detalhe/conversa.jsonl messages exchanged with the model, reasoning included
  detalhe/snapshots/   large tool results, referenced from passos.jsonl

Everything goes through the Redactor. Writing never raises: a disk problem
costs the log, not the task.
"""

import json
import logging
from datetime import datetime
from pathlib import Path

from sessions.redaction import Redactor


WARNING = "Não foi possível escrever o log Call2Cart; a execução continua sem esse registo."
INLINE_RESULT_CHARS = 1500
STATUS_LABELS = {"completed": "concluída", "error": "erro", "cancelled": "cancelada"}


def one_line(text: str) -> str:
    return " ".join(str(text).split())


class SessionLog:
    def __init__(self, root: Path, session_id: str, request: str, started_at: datetime, *,
                 model: str | None = None, secrets=()):
        self.redact = Redactor(secrets)
        local = started_at.astimezone()
        self.session_id, self.started_at, self.model = session_id, local.isoformat(timespec="seconds"), model
        self.directory = root / local.strftime("%Y-%m-%d") / f"{local:%H-%M-%S}_{session_id[:8]}"
        self.detail = self.directory / "detalhe"
        self.snapshots = 0
        self.ready = self.enabled = False
        self.warned = False
        try:
            try:
                self.directory.mkdir(parents=True, exist_ok=False)
            except FileExistsError:
                self.directory = self.directory.with_name(f"{local:%H-%M-%S}_{session_id}")
                self.detail = self.directory / "detalhe"
                self.directory.mkdir(parents=True, exist_ok=False)
            self.detail.mkdir()
            self.ready = self.enabled = True
        except OSError:
            self.warning()
        self._append("resumo.md", "# Sessão Call2Cart\n\n"
                     f"- Pedido: {self._clean(request)}\n- Modelo: {self._clean(model or 'desconhecido')}\n"
                     f"- Início: {self.started_at}\n- ID: {session_id}\n\n## Passos\n\n")

    def warning(self):
        if not self.warned:
            logging.getLogger("call2cart.logs").warning(WARNING)
            self.warned = True

    def _clean(self, text) -> str:
        return one_line(self.redact.text(str(text)))

    def _scrub(self, value):
        if isinstance(value, str):
            return self.redact.text(value)
        if isinstance(value, dict):
            return {str(key): self._scrub(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [self._scrub(item) for item in value]
        return value if value is None or isinstance(value, (bool, int, float)) else self.redact.text(str(value))

    def _append(self, name: str, text: str):
        if not self.enabled:
            return
        try:
            with (self.directory / name).open("a", encoding="utf-8") as stream:
                stream.write(text)
        except (OSError, UnicodeError):
            self.enabled = False
            self.warning()

    def _json_line(self, name: str, entry: dict):
        data = {"at": datetime.now().astimezone().isoformat(timespec="milliseconds"), **self._scrub(entry)}
        self._append(f"detalhe/{name}", json.dumps(data, ensure_ascii=False) + "\n")

    def step(self, text: str):
        """One readable line in resumo.md."""
        self._append("resumo.md", f"- {datetime.now().astimezone():%H:%M:%S} — {self._clean(text)}\n")

    def event(self, kind: str, **data):
        """Technical entry in passos.jsonl: stages, approvals, guardrails."""
        self._json_line("passos.jsonl", {"type": kind, **data})

    def tool(self, call_id: str, tool: str, arguments, *, status: str, duration_ms: int | None = None,
             result: str | None = None, error: str | None = None):
        entry = {"type": "tool", "call_id": call_id, "tool": tool, "arguments": arguments,
                 "status": status, "duration_ms": duration_ms, "error": error}
        if result is not None:
            entry["result_chars"] = len(result)
            if len(result) > INLINE_RESULT_CHARS:
                entry["result_file"] = self._snapshot(result)
            else:
                entry["result"] = result
        self._json_line("passos.jsonl", entry)

    def _snapshot(self, text: str) -> str | None:
        if not self.enabled:
            return None
        self.snapshots += 1
        name = f"snapshots/{self.snapshots:03d}.txt"
        try:
            (self.detail / "snapshots").mkdir(exist_ok=True)
            (self.detail / name).write_text(self.redact.text(text), encoding="utf-8")
            return name
        except (OSError, UnicodeError):
            self.warning()
            return None

    def message(self, role: str, **content):
        """One message exchanged with the model (or a Codex reasoning/commentary item)."""
        self._json_line("conversa.jsonl", {"role": role, **content})

    def finish(self, status: str, answer: str, summary: list[str], metrics: dict):
        lines = [f"Estado: {STATUS_LABELS.get(status, status)}", *summary]
        self._append("resumo.md", "\n## Resultado\n\n" + "".join(f"- {self._clean(line)}\n" for line in lines)
                     + "\n" + self.redact.text(answer).strip() + "\n")
        if not self.ready:
            return
        data = {"session_id": self.session_id, "started_at": self.started_at, "model": self.model, **self._scrub(metrics)}
        try:
            (self.detail / "sessao.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        except (OSError, UnicodeError):
            self.warning()
