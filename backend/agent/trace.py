"""Um relato legível das decisões e ações observáveis de uma execução."""

import re
from datetime import datetime, timezone
from pathlib import Path

from llm.ollama_client import MODEL


class AgentTrace:
    def __init__(self, directory: Path | None, request: str):
        self.path = directory / "agent.md" if directory else None
        self.last_url = None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                "# Percurso do agente\n\n"
                f"**Pedido:** {request}\n\n"
                f"**Modelo:** {MODEL}\n\n"
                f"**Início (UTC):** {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n\n",
                encoding="utf-8",
            )

    def write(self, text: str) -> None:
        # Grava logo cada evento: uma execução interrompida conserva o percurso até aí.
        if self.path:
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(text + "\n\n")

    def step(self, number: int, elapsed: float, assistant: dict) -> None:
        self.write(f"## Passo {number} · decisão em {elapsed:.2f} s")
        calls = assistant.get("tool_calls", [])
        if not calls:
            self.write("**Escolha do agente:** responder ao utilizador.")
            return
        for call in calls:
            function = call.get("function", {})
            name = function.get("name", "desconhecida")
            args = function.get("arguments", {})
            descriptions = {
                "browser_navigate": "abrir uma página",
                "browser_snapshot": "observar o estado atual da página",
                "browser_type": "preencher e submeter a pesquisa",
                "browser_click": "clicar num elemento",
            }
            self.write(f"**Escolha do agente:** {descriptions.get(name, name)} (`{name}`).")
            # Mostra os dados úteis da escolha; o JSON completo já está no log de debug.
            if isinstance(args, dict):
                if name == "browser_navigate":
                    self.write(f"**Destino escolhido:** {args.get('url', '(não indicado)')}")
                elif name == "browser_type":
                    self.write(f"**Texto escolhido:** {args.get('text', '(não indicado)')}")
                    self.write(f"**Campo escolhido:** {args.get('element') or args.get('target', '(não indicado)')}")
                    self.write("**Submeter pesquisa:** " + ("sim" if args.get("submit") else "não"))
                elif name == "browser_click":
                    self.write(f"**Elemento escolhido:** {args.get('element') or args.get('target', '(não indicado)')}")

    def result(self, name: str, text: str, elapsed: float, *, results_read: bool) -> None:
        # Resume só o estado reportado; o conteúdo completo fica no log técnico.
        summaries = {"browser_navigate": "página aberta", "browser_type": "pesquisa submetida",
                     "browser_click": "clique concluído; é necessária nova observação",
                     "browser_snapshot": "resultados da pesquisa observados" if results_read else "página observada"}
        lines = [f"**Resultado:** {summaries.get(name, 'ação concluída')} ({elapsed:.2f} s)."]
        for field, label in [("Page Title", "Página"), ("Page URL", "URL")]:
            match = re.search(rf"^- {field}: (.+)$", text, re.MULTILINE)
            if match:
                # Não repete o mesmo URL em todos os passos de observação.
                if field == "Page URL":
                    if match[1] == self.last_url:
                        continue
                    self.last_url = match[1]
                lines.append(f"- {label}: {match[1]}")
        self.write(lines[0] + ("\n\n" + "\n".join(lines[1:]) if len(lines) > 1 else ""))
