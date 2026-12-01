"""Guardrail de código: controlos do carrinho só depois de uma aprovação humana aceite.

Generic for any shop. The server reads every page snapshot that passes through
it, so it knows the accessible name behind each reference ([ref=e12] →
button "Adicionar ao carrinho"). Clicking, typing into or selecting a control
whose name says it changes the cart (adicionar, remover, +, −, quantidade,
esvaziar...) needs an approved cart_request_approval first.

An approval opens a window for the clicks of that one operation. Reaching the
product first (search, opening its page) is fine. The window closes when the
agent asks for the next approval, moves to another page after using a cart
control, or uses more clicks than the operation can need. It is a heuristic on control names: an oddly named button
can slip through, and a harmless one with one of these words stays blocked
until the agent asks for approval. Words from the page code count as part of
the name: header hints from ControlHints, and, for any other control with no
name, the words read when the agent tries to use it. So an unnamed "+" icon
whose code says "add-cart" is a cart control.

Actions must target a reference from the latest page reading: a CSS selector
or a stale reference would hide from this guard what is being clicked.
"""

import re

from fastmcp.server.middleware import Middleware

from mcp_server.middleware.blocked import GuardBlocked
from mcp_server.middleware.control_hints import page_words


SNAPSHOT_LINE = re.compile(r"-\s+(\w+)(?:\s+\"((?:[^\"\\]|\\.)*)\")?[^\n]*?\[ref=(\w+)\](?: \[[^\]\n]*\])*(?::[ \t]*([^\n]+))?")
HINT_LINE = re.compile(r"\[ref=(\w+)\][^\n]*?\[hint: ([^\]\n]+)\]")
PAGE_URL = re.compile(r"Page URL:\s*(\S+)")
CART_WORDS = re.compile(
    r"adicionar|acrescentar|\badd\b|remover|retirar|eliminar|apagar|\bremove\b|\bdelete\b|"
    r"esvaziar|limpar\s+(o\s+)?carrinho|empty\s+(cart|basket)|clear\s+(cart|basket)|"
    r"aumentar|diminuir|increase|decrease|quantidade|quantity", re.I)
CART_SYMBOLS = {"+", "−", "–", "-", "×", "🗑"}
ACTION_TOOLS = {"browser_click", "browser_type", "browser_select_option", "browser_press_key"}
TARGETED_TOOLS = {"browser_click", "browser_type", "browser_select_option"}
EXTRA_CLICKS = 1   # A confirmation dialog or a quantity picker.
MESSAGE = ("Bloqueado pelo Call2Cart: alteração ao carrinho sem aprovação. Chama primeiro cart_request_approval "
           "com o produto, a operação e a quantidade desta alteração; só depois de approved podes usar este controlo.")


UNKNOWN_TARGET = ("Recusado pelo Call2Cart: target tem de ser a referência de um elemento da leitura mais recente "
                  "da página (por exemplo e67, tal como aparece em [ref=e67]); seletores e referências antigas não "
                  "são aceites. Lê a página com browser_snapshot e usa uma referência dessa leitura.")


class CartBlocked(GuardBlocked):
    def __init__(self, reason: str, message: str = MESSAGE):
        super().__init__("cart", reason, message)


def result_text(result) -> str:
    return "\n".join(getattr(part, "text", "") or "" for part in getattr(result, "content", None) or [])


def element_labels(text: str) -> dict[str, list[str]]:
    """ref → [accessible name, inline text] for every element line of a snapshot."""
    labels = {ref: [name.replace('\\"', '"'), inline.strip()] for _, name, ref, inline in SNAPSHOT_LINE.findall(text)}
    for ref, hint in HINT_LINE.findall(text):
        labels.setdefault(ref, []).append(hint)
    return labels


def target_ref(arguments: dict) -> str | None:
    value = arguments.get("target") or arguments.get("ref")
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\[?(?:ref=)?(\w+)\]?", value.strip())
    return match.group(1) if match else None


def changes_cart(labels: list[str]) -> bool:
    return any(CART_WORDS.search(label) or label.strip() in CART_SYMBOLS for label in labels if label)


class CartGuard(Middleware):
    def __init__(self, browser=None):
        self.browser = browser          # Upstream Playwright client, to read unnamed controls.
        self.labels: dict[str, list[str]] = {}
        self.page_url: str | None = None
        self.clicks_left = 0            # Cart actions still allowed for the approved operation.
        self.window_url: str | None = None
        self.used = False               # A cart control was used inside the current window.

    def close_window(self):
        self.clicks_left, self.used, self.window_url = 0, False, None

    def is_cart_action(self, tool: str, arguments: dict) -> bool:
        if tool not in ACTION_TOOLS:
            return False
        ref = target_ref(arguments)
        labels = [*(self.labels.get(ref, []) if ref else []), str(arguments.get("element") or "")]
        if tool == "browser_press_key":
            # Enter on a focused quantity field submits it; other keys do not change the cart.
            return arguments.get("key") == "Enter" and changes_cart(labels)
        return changes_cart(labels)

    def before(self, tool: str, arguments: dict):
        if tool == "cart_request_approval":
            self.close_window()
        elif tool in TARGETED_TOOLS and target_ref(arguments) not in self.labels:
            raise CartBlocked("unknown_target", UNKNOWN_TARGET)
        elif self.is_cart_action(tool, arguments):
            if self.clicks_left <= 0:
                raise CartBlocked("no_approval")
            if not self.used:
                self.window_url = self.page_url  # The operation happens on this page.
            self.clicks_left -= 1
            self.used = True

    def after(self, tool: str, arguments: dict, result):
        text = result_text(result)
        url = PAGE_URL.search(text)
        if url:
            self.page_url = url.group(1)
            if self.used and self.window_url and self.page_url != self.window_url:
                self.close_window()  # The operation's page was left: the next item needs its own approval.
        if tool == "cart_request_approval":
            decision = re.search(r'"decision"\s*:\s*"(\w+)"', text)
            if decision and decision.group(1) == "approved":
                proposal = arguments.get("proposal") if isinstance(arguments.get("proposal"), dict) else {}
                quantity = proposal.get("quantity")
                self.clicks_left = (quantity if isinstance(quantity, int) and quantity > 0 else 1) + EXTRA_CLICKS
                self.window_url, self.used = None, False
            return
        labels = element_labels(text)
        if labels:
            self.labels = labels if tool == "browser_snapshot" else {**self.labels, **labels}

    async def learn(self, tool: str, arguments: dict):
        """Before acting on a control with no name or hint, read its words from the page code."""
        ref = target_ref(arguments)
        if self.browser is None or tool not in TARGETED_TOOLS or ref not in self.labels or any(self.labels[ref]):
            return
        words = await page_words(self.browser, ref)
        if words:
            self.labels[ref].append(words)

    async def on_call_tool(self, context, call_next):
        tool, arguments = context.message.name, context.message.arguments or {}
        await self.learn(tool, arguments)
        self.before(tool, arguments)
        result = await call_next(context)
        self.after(tool, arguments, result)
        return result
