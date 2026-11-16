"""Structured final results, grounded in observed links and approval metadata."""

import json
import re
from urllib.parse import parse_qsl, urljoin, urlsplit

from pydantic import BaseModel, ConfigDict, Field

from agent.session import CartChange, Product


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


def public_product_url(value: str | None) -> str | None:
    if not value or len(value) > 1500 or "\\" in value or any(character.isspace() for character in value):
        return None
    try:
        url = urlsplit(value)
        if (url.scheme not in {"https", "http"} or not url.hostname or url.username or url.password
                or any(key.lower() in {"token", "password", "access_token", "refresh_token", "id_token", "code", "session", "sessionid", "session_id", "cookie", "authorization"}
                       for key, _ in parse_qsl(url.query))):
            return None
        url.port  # Reject malformed ports without doing DNS/network access.
    except ValueError:
        return None
    return value


class ObservedLinks:
    """Keep URLs only in memory; never retain snapshots or tool arguments."""

    def __init__(self):
        self.urls: set[str] = set()
        self.page_url: str | None = None

    def collect(self, result: dict):
        for part in result.get("content", []):
            if not isinstance(part, dict) or part.get("type") != "text":
                continue
            text = part.get("text", "")
            if not isinstance(text, str):
                continue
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


def result_lists(result: ShoppingResult, approvals: list, links: ObservedLinks,
                 windows: dict[str, dict], tools: list[dict]) -> tuple[list[Product], list[CartChange]]:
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
        observed = any(tool["tool"] in {"browser_snapshot", "browser_find"} and
                       any(action["finished_ms"] <= tool["started_ms"] for action in mutations) for tool in calls)
        proposal = entry.proposal
        if not observed:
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
