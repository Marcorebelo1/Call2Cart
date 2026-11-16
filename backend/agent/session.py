"""Dados públicos de uma execução, separados dos registos de diagnóstico."""

import json
from datetime import datetime, timezone
from time import perf_counter
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field


class Product(BaseModel):
    name: str
    url: str


class AgentReportContent(BaseModel):
    answer: str = Field(min_length=1, max_length=800)
    products: list[Product] = Field(max_length=2)
    activity: list[str] = Field(max_length=16)


class CartProduct(BaseModel):
    name: str
    quantity: int = Field(gt=0)


class Activity(BaseModel):
    elapsed_ms: int
    description: str


class CartChange(BaseModel):
    approval_id: str
    operation: Literal["add", "remove", "set_quantity", "clear"]
    name: str | None
    quantity: int | None
    quantity_after: int
    url: str | None


class SessionSummary(BaseModel):
    id: str
    started_at: datetime
    duration_ms: int
    status: Literal["completed", "error", "cancelled"]
    request: str
    description: str
    products: list[Product]
    cart: list[CartProduct] = Field(default_factory=list)
    operations: list[Activity]
    cart_changes: list[CartChange] = Field(default_factory=list)


class SessionReport:
    def __init__(self, request: str, *, live: bool = False):
        self.request = request
        self.live = live
        self.started_at = datetime.now(timezone.utc)
        self.started = perf_counter()
        self.operations: list[Activity] = []
        self.products: list[Product] = []
        self.cart_changes: dict[str, tuple[str, int]] = {}

    def record_cart_change(self, path: str, name: str, delta: int) -> None:
        quantity = self.cart_changes.get(path, (name, 0))[1] + delta
        self.cart_changes[path] = (name, quantity)

    def elapsed_ms(self) -> int:
        return round((perf_counter() - self.started) * 1000)

    def add_activity(self, description: str) -> None:
        self.operations.append(Activity(elapsed_ms=self.elapsed_ms(), description=description))

    def finish(self, run_id: str, status: Literal["completed", "error", "cancelled"], description: str) -> SessionSummary:
        return SessionSummary(id=run_id, started_at=self.started_at, duration_ms=self.elapsed_ms(),
                              status=status, request=self.request, description=description,
                              products=self.products, operations=self.operations,
                              cart=[CartProduct(name=name, quantity=quantity)
                                    for name, quantity in self.cart_changes.values() if quantity > 0])


def read_final_answer(content: str, snapshot: str, report: SessionReport) -> str:
    # A resposta textual continua utilizável quando o modelo não segue o formato.
    candidate = content.removeprefix("```json").removesuffix("```").strip()
    try:
        data = json.loads(candidate)
    except ValueError:
        return "" if candidate.startswith("{") else content
    answer = data.get("answer") if isinstance(data, dict) else None
    if not isinstance(answer, str) or not answer.strip():
        return ""
    activity = data.get("activity")
    if not report.live and isinstance(activity, list) and len(activity) == len(report.operations):
        for operation, entry in zip(report.operations, activity):
            description = " ".join(entry.split()) if isinstance(entry, str) else ""
            if 0 < len(description) <= 160:
                operation.description = description
    products = data.get("products")
    if isinstance(products, list):
        seen = set()
        observed_urls = {line.partition("/url: ")[2].strip() for line in snapshot.splitlines()
                         if "/url: " in line}
        for item in products[:2]:
            if not isinstance(item, dict):
                continue
            name, url = item.get("name"), item.get("url")
            if not isinstance(name, str) or not isinstance(url, str):
                continue
            name, url = name.strip(), url.strip()
            if url.startswith("/produto/"):
                url = "https://www.continente.pt" + url
            try:
                parsed = urlsplit(url)
            except ValueError:
                continue
            if (name and len(name) <= 200 and parsed.scheme == "https"
                    and parsed.netloc == "www.continente.pt" and parsed.path.startswith("/produto/")
                    and not parsed.query and not parsed.fragment
                    and (url in observed_urls or parsed.path in observed_urls)
                    and name.casefold() in snapshot.casefold() and url not in seen):
                report.products.append(Product(name=name, url=url))
                seen.add(url)
    return answer.strip()
