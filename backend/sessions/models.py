"""Dados públicos de uma execução, separados dos registos de diagnóstico."""

from datetime import datetime, timezone
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, Field

from approvals import Approval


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
    model: str | None = None  # Missing in summaries saved before model choice existed.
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
    def __init__(self, request: str, model: str | None = None):
        self.request, self.model = request, model
        self.started_at = datetime.now(timezone.utc)
        self.started = perf_counter()
        self.operations: list[Activity] = []
        self.products: list[Product] = []

    def elapsed_ms(self) -> int:
        return round((perf_counter() - self.started) * 1000)

    def finish(self, run_id: str, status: Literal["completed", "error", "cancelled"], description: str) -> SessionSummary:
        return SessionSummary(id=run_id, model=self.model, started_at=self.started_at, duration_ms=self.elapsed_ms(),
                              status=status, request=self.request, description=description,
                              products=self.products, operations=self.operations)


class Operation(BaseModel):
    id: str
    elapsed_ms: int
    description: str
    status: Literal["running", "completed", "error", "cancelled"]
    tool: str | None = None
    duration_ms: int | None = None


class Progress(BaseModel):
    id: str
    model: str | None = None
    status: Literal["running", "waiting_approval", "cancelling", "completed", "error", "cancelled"]
    operations: list[Operation]
    session: SessionSummary | None = None
    run_id: str
    error_code: str | None = None
    pending_approval: Approval | None = None
    approvals: list[Approval] = Field(default_factory=list)
