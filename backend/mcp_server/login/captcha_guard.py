"""Guardrail de código: o agente não interage com verificações anti-robô (CAPTCHA).

Generic for any site. Like the cart guard, it reads every snapshot that passes
through the server, so it knows the name behind each reference. A click, key,
typed text or login_fill aimed at a control whose name (or the element name
the model gives) says CAPTCHA / "I'm not a robot" is refused, and the model is
told to ask the person instead. It is a heuristic on names: a check drawn with
no accessible text cannot be recognised.
"""

import re

from fastmcp.server.middleware import Middleware

from mcp_server.middleware.blocked import GuardBlocked
from mcp_server.middleware.cart_guard import element_labels, result_text, target_ref


CAPTCHA_WORDS = re.compile(
    r"captcha|turnstile|n[ãa]o\s+sou\s+um\s+rob[ôo]|n[ãa]o\s+[ée]\s+um\s+rob[ôo]|not\s+a\s+robot|"
    r"are\s+you\s+(a\s+)?human|verify\s+you\s+are\s+human|verifica[çc][ãa]o\s+humana", re.I)
ACTION_TOOLS = {"browser_click", "browser_type", "browser_press_key", "browser_select_option", "browser_hover",
                "login_fill"}
MESSAGE = ("Blocked by Call2Cart: never interact with a CAPTCHA or an \"I'm not a robot\" check. "
           "Call login_ask_person with kind='human_check' and wait for the person to solve it.")


class CaptchaBlocked(GuardBlocked):
    def __init__(self, reason: str):
        super().__init__("captcha", reason, MESSAGE)


class CaptchaGuard(Middleware):
    def __init__(self):
        self.labels: dict[str, list[str]] = {}

    def check(self, tool: str, arguments: dict):
        if tool not in ACTION_TOOLS:
            return
        if CAPTCHA_WORDS.search(str(arguments.get("element") or "")):
            raise CaptchaBlocked("element")
        ref = target_ref(arguments)
        if ref and any(CAPTCHA_WORDS.search(label) for label in self.labels.get(ref, []) if label):
            raise CaptchaBlocked("target")

    async def on_call_tool(self, context, call_next):
        tool, arguments = context.message.name, context.message.arguments or {}
        self.check(tool, arguments)
        result = await call_next(context)
        labels = element_labels(result_text(result))
        if labels:
            self.labels = labels if tool == "browser_snapshot" else {**self.labels, **labels}
        if any(CAPTCHA_WORDS.search(label) for names in labels.values() for label in names if label):
            add_note(result, NOTE)
        return result


NOTE = ("[Call2Cart: this page shows a CAPTCHA or \"I'm not a robot\" check. It is not a verification code. "
        "Do not interact with it: call login_ask_person with kind='human_check' and wait for the person.]")


def add_note(result, note: str):
    """Append a note to the first text part of a tool result, like the control hints do."""
    for part in getattr(result, "content", None) or []:
        if isinstance(getattr(part, "text", None), str):
            part.text = part.text.rstrip("\n") + "\n\n" + note
            return
