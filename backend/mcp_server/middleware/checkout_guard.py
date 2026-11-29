"""Guardrail de código: o agente nunca chega a um checkout, pagamento ou encomenda.

Generic for any shop: it looks at navigation URLs, at the human-readable
element names Playwright receives for clicks, and at the page URL reported by
each result. Cart pages stay allowed even when a shop serves them under
/checkout/. A prompt can be ignored by the model; this middleware cannot.
"""

import re

from fastmcp.server.middleware import Middleware

from mcp_server.middleware.blocked import GuardBlocked


CHECKOUT_PATH = re.compile(r"checkout|payment|pagamento|pagar|finalizar|confirmar-encomenda|order[-/]?confirm|place-?order", re.I)
CART_PATH = re.compile(r"carrinho|cart|basket|cesto|bag", re.I)
CHECKOUT_ELEMENT = re.compile(
    r"finalizar\s+(a\s+)?(compra|encomenda)|checkout|\bpagar\b|pagamento|confirmar\s+(a\s+)?encomenda|"
    r"comprar\s+agora|buy\s+now|place\s+order|proceed\s+to\s+(checkout|payment)|pay\s+now", re.I)
PAGE_URL = re.compile(r"Page URL:\s*(https?://\S+)")
LEAVE_TOOLS = {"browser_navigate", "browser_navigate_back", "browser_snapshot", "browser_find", "browser_tabs",
               "browser_wait_for", "browser_close", "cart_request_approval"}
MESSAGE = ("Bloqueado pelo Call2Cart: checkout, pagamento e submissão de encomendas não são permitidos. "
           "Volta ao carrinho ou continua a pesquisa.")


class CheckoutBlocked(GuardBlocked):
    def __init__(self, reason: str):
        super().__init__("checkout", reason, MESSAGE)


def is_checkout_url(url: str) -> bool:
    path = re.sub(r"^https?://[^/]+", "", url)
    return bool(CHECKOUT_PATH.search(path)) and not CART_PATH.search(path)


def result_page_url(result) -> str | None:
    for part in getattr(result, "content", None) or []:
        match = PAGE_URL.search(getattr(part, "text", "") or "")
        if match:
            return match.group(1)
    return None


class CheckoutGuard(Middleware):
    def __init__(self):
        self.on_checkout_page = False

    def check(self, tool: str, arguments: dict):
        if tool == "browser_navigate" and is_checkout_url(str(arguments.get("url", ""))):
            raise CheckoutBlocked("navigate")
        if tool in {"browser_click", "browser_select_option", "browser_press_key"} and \
                CHECKOUT_ELEMENT.search(str(arguments.get("element", ""))):
            raise CheckoutBlocked("element")
        if self.on_checkout_page and tool not in LEAVE_TOOLS:
            raise CheckoutBlocked("checkout_page")

    async def on_call_tool(self, context, call_next):
        self.check(context.message.name, context.message.arguments or {})
        result = await call_next(context)
        url = result_page_url(result)
        if url is not None:
            self.on_checkout_page = is_checkout_url(url)
        return result
