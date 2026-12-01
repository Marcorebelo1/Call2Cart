"""Structured final results, grounded in observed links and approval metadata."""

import json
import re
from urllib.parse import urljoin

from pydantic import BaseModel, ConfigDict, Field

from sessions.models import CartChange, Product
from sessions.urls import public_product_url


class FoundProduct(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=240)
    url: str = Field(min_length=1, max_length=1500)


class VerifiedChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approval_id: str = Field(min_length=1, max_length=64)
    verified: bool = Field(strict=True)
    quantity_after: int | None = Field(ge=0, le=1000000, strict=True)
    product_url: str | None = Field(max_length=1500)


class ShoppingResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=20000)
    products: list[FoundProduct] = Field(max_length=5)
    cart_changes: list[VerifiedChange] = Field(max_length=64)


class ObservedLinks:
    """Keep URLs only in memory; never retain snapshots or tool arguments."""

    def __init__(self):
        self.urls: set[str] = set()
        self.page_url: str | None = None

    def collect(self, result: dict):
        for part in result.get("content", []):
            if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                self.collect_text(part["text"])

    def collect_text(self, text: str):
        # Generic Playwright output metadata, not a shop/DOM classifier.
        page = re.search(r"Page URL:\s*(https?://\S+)", text)
        if page:
            self.page_url = public_product_url(page.group(1))
        candidates = re.findall(r"https?://[^\s<>\"'`]+", text)
        candidates += [urljoin(self.page_url, match.strip("\"'"))
                       for match in re.findall(r"/url:\s*([^\s]+)", text) if self.page_url]
        for value in candidates[:512]:
            url = public_product_url(value.rstrip(")],;"))
            if url and len(self.urls) < 2048:
                self.urls.add(url)

    def known(self, value: str | None) -> str | None:
        return value if public_product_url(value) and value in self.urls else None


def decode_result(text: str) -> ShoppingResult | None:
    # Compatibility with plain-text adapters/older responses; no free-text extraction.
    if not text.lstrip().startswith("{"):
        return None
    return ShoppingResult.model_validate(json.loads(text))


# Generic words a page uses for an empty cart (Portuguese and English), never a shop's own text.
EMPTY_CART = re.compile(r"vazi[oa]|\bempty\b|sem (produtos|artigos)|n[ãa]o (tem|há|existem) (produtos|artigos)|"
                        r"\b0 (artigos|produtos|itens|items)\b", re.I)
PAGE_URL = re.compile(r"Page URL:\s*(\S+)", re.I)


def mentions(text: str, name: str | None) -> bool:
    """Every word of the approved product name appears in a page reading."""
    words = [word for word in re.findall(r"\w+", (name or "").casefold()) if len(word) > 2]
    return bool(words) and all(word in text for word in words)


def page_of(text: str) -> str | None:
    match = PAGE_URL.search(text)
    return match.group(1) if match else None


def shows_change(proposal, before: list[str], after: list[str]) -> bool:
    """The page readings themselves show the approved change, not just the agent's claim.

    before/after: casefolded readings (snapshots, find results) taken before the
    first action of the operation, and after it inside its approval window. A
    line that disappears must be read on the same page where the product was
    seen; a different page that simply lacks the product proves nothing.
    Removing units may also empty the line (removing 1 of 1).
    """
    if not after:
        return False
    if proposal.operation == "clear":
        return any(EMPTY_CART.search(text) for text in after)
    if proposal.operation == "remove":
        pages = {page_of(text) for text in before if mentions(text, proposal.product_name)}
        last = after[-1]
        gone = page_of(last) in pages - {None} and not mentions(last, proposal.product_name)
        if proposal.quantity is None or gone:
            return gone
    return any(mentions(text, proposal.product_name) for text in after)


def result_lists(result: ShoppingResult, approvals: list, links: ObservedLinks,
                 windows: dict[str, dict], tools: list[dict],
                 readings: dict[str, str] | None = None) -> tuple[list[Product], list[CartChange]]:
    """readings: tool call id -> casefolded page text of each snapshot/find result."""
    readings = readings or {}
    products, changes, seen_urls, seen_approvals = [], [], set(), set()
    for product in result.products:
        url = links.known(product.url)
        if url and url not in seen_urls:
            products.append(Product(name=product.name, url=url))
            seen_urls.add(url)
    entries = {entry.id: entry for entry in approvals}
    for change in result.cart_changes:
        entry = entries.get(change.approval_id)
        window = windows.get(change.approval_id, {})
        start, end = window.get("approved"), window.get("end", float("inf"))
        if (not change.verified or entry is None or entry.status != "approved" or start is None
                or change.approval_id in seen_approvals or change.quantity_after is None):
            continue
        calls = [tool for tool in tools if tool["status"] == "completed" and start <= tool["started_ms"] < end]
        mutations = [tool for tool in calls if tool["tool"] in {"browser_click", "browser_type", "browser_press_key", "browser_select_option"}]
        first = min((action["finished_ms"] for action in mutations), default=None)
        def read(pool):
            return [tool for tool in pool if tool["status"] == "completed" and tool.get("id") in readings
                    and tool["tool"] in {"browser_snapshot", "browser_find"}]
        # The product is usually read on the cart page before asking for approval.
        before = [readings[tool["id"]] for tool in read(tools) if first is not None and tool["started_ms"] < first]
        after = [readings[tool["id"]] for tool in read(calls) if first is not None and tool["started_ms"] >= first]
        proposal = entry.proposal
        if not shows_change(proposal, before, after):
            continue
        if proposal.operation == "set_quantity" and change.quantity_after != proposal.quantity:
            continue
        if (proposal.operation == "clear" or (proposal.operation == "remove" and proposal.quantity is None)) and change.quantity_after != 0:
            continue
        if proposal.operation == "add" and change.quantity_after < proposal.quantity:
            continue
        url = links.known(proposal.product_url or change.product_url) if proposal.operation != "clear" else None
        changes.append(CartChange(approval_id=entry.id, operation=proposal.operation,
                                  name=proposal.product_name, quantity=proposal.quantity,
                                  quantity_after=change.quantity_after, url=url))
        seen_approvals.add(entry.id)
    changes.sort(key=lambda change: windows[change.approval_id]["approved"])
    return products, changes
