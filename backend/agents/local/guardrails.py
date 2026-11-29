"""Guardrails do loop local: param ciclos patológicos sem limitar o raciocínio.

They never pick actions for the model and never hide tools. They only answer
an invalid or repeated call with an explanatory error, and end the task when
the model keeps going round in circles.
"""

import json
from dataclasses import dataclass

from agents.base import AgentError


@dataclass(frozen=True)
class Limits:
    max_tool_calls: int = 60          # Browser and approval calls in one task.
    max_repeats: int = 3              # Identical consecutive calls before a warning.
    max_repeat_warnings: int = 2      # Warnings before the task stops.
    max_invalid_in_a_row: int = 3     # Unknown tools or invalid arguments.
    max_replies_without_tools: int = 3


class Guardrails:
    def __init__(self, limits: Limits, allowed: set[str]):
        self.limits, self.allowed = limits, allowed
        self.tool_calls = self.invalid_in_a_row = self.text_replies = self.repeat_warnings = 0
        self.last_call, self.repeats = None, 0
        self.triggered: list[str] = []

    def stop(self, code: str, message: str):
        self.triggered.append(code)
        raise AgentError(code, message)

    def reply_without_tools(self) -> str:
        """Model wrote text instead of calling a tool. Returns the nudge to send back."""
        self.text_replies += 1
        if self.text_replies > self.limits.max_replies_without_tools:
            self.stop("no_finish", "O modelo local respondeu sem usar ferramentas nem terminar a tarefa.")
        self.triggered.append("reply_without_tools")
        return ("Continue the task with a tool call. When the task is done or cannot be done, "
                "call finish with answer, products and cart_changes.")

    def check(self, name: str, arguments: dict) -> str | None:
        """None when the call may run; otherwise the error text returned to the model."""
        self.text_replies = 0
        problem = self.invalid(name, arguments)
        if problem:
            self.invalid_in_a_row += 1
            self.triggered.append("invalid_call")
            if self.invalid_in_a_row > self.limits.max_invalid_in_a_row:
                self.stop("invalid_tool_calls", "O modelo local fez demasiadas chamadas inválidas seguidas.")
            return problem
        self.invalid_in_a_row = 0
        if name == "finish":
            return None
        self.tool_calls += 1
        if self.tool_calls > self.limits.max_tool_calls:
            self.stop("step_limit", "O agente local atingiu o número máximo de passos sem terminar.")
        signature = (name, json.dumps(arguments, sort_keys=True, ensure_ascii=False))
        self.repeats = self.repeats + 1 if signature == self.last_call else 1
        self.last_call = signature
        if self.repeats > self.limits.max_repeats:
            self.repeat_warnings += 1
            self.triggered.append("repeated_call")
            if self.repeat_warnings > self.limits.max_repeat_warnings:
                self.stop("repetition_loop", "O agente local repetiu a mesma ação sem progresso.")
            return (f"You called {name} with the same arguments {self.repeats} times in a row and nothing changed. "
                    "Look at the page again or try a different approach.")
        return None

    def invalid(self, name: str, arguments: dict) -> str | None:
        if name not in self.allowed:
            return f"Unknown tool {name!r}. Available tools: {', '.join(sorted(self.allowed))}."
        if "_invalid" in arguments:
            return f"The arguments for {name} were not a valid JSON object. Call it again with valid arguments."
        return None
