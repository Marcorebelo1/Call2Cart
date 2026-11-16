"""Dados públicos de uma execução, separados dos registos de diagnóstico."""

from datetime import datetime, timezone
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, Field


class Product(BaseModel):
    name: str
    url: str


class CartProduct(BaseModel):
    # Compatibilidade com resumos anteriores às alterações estruturadas.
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
    def __init__(self, request: str):
        self.request = request
        self.started_at = datetime.now(timezone.utc)
        self.started = perf_counter()
        self.operations: list[Activity] = []
        self.products: list[Product] = []

    def elapsed_ms(self) -> int:
        return round((perf_counter() - self.started) * 1000)

    def finish(self, run_id: str, status: Literal["completed", "error", "cancelled"], description: str) -> SessionSummary:
        return SessionSummary(id=run_id, started_at=self.started_at, duration_ms=self.elapsed_ms(),
                              status=status, request=self.request, description=description,
                              products=self.products, operations=self.operations)
