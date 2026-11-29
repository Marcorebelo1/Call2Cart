"""Cart approval contract and in-memory coordination, independent of the agent/MCP."""

import asyncio
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sessions.urls import public_product_url


APPROVAL_SECONDS = 300
APPROVAL_TRANSPORT_SECONDS = 330
Decision = Literal["approved", "rejected", "expired", "cancelled"]


class CartProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)
    shop: str = Field(min_length=1, max_length=120)
    operation: Literal["add", "remove", "set_quantity", "clear"]
    product_name: str | None = Field(default=None, min_length=1, max_length=240)
    quantity: int | None = Field(default=None, ge=0, le=1000, strict=True)
    package: str | None = Field(default=None, max_length=120)
    total_price: Decimal | None = Field(default=None, ge=0, le=1000000)
    unit_price: Decimal | None = Field(default=None, ge=0, le=1000000)
    unit: str | None = Field(default=None, max_length=40)
    currency: str | None = Field(default=None, max_length=12)
    product_url: str | None = Field(default=None, max_length=1500)
    substitution: str | None = Field(default=None, max_length=240)

    @model_validator(mode="after")
    def coherent_operation(self):
        if self.operation != "clear" and not self.product_name:
            raise ValueError("Indica o produto escolhido em product_name (nome observado na página).")
        if self.operation in {"add", "set_quantity"} and self.quantity is None:
            raise ValueError("Indica a quantidade em quantity (número inteiro).")
        if self.operation in {"add", "remove"} and self.quantity == 0:
            raise ValueError("Em add/remove, quantity tem de ser positiva (ou omitida em remove para retirar a linha).")
        if self.operation == "clear" and (self.product_name is not None or self.quantity is not None):
            raise ValueError("Em clear (esvaziar o carrinho) não indiques product_name nem quantity.")
        if self.product_url is not None and public_product_url(self.product_url) is None:
            raise ValueError("Em product_url usa o URL absoluto e público do produto, sem credenciais.")
        return self


class Approval(BaseModel):
    id: str
    proposal: CartProposal
    created_at: datetime
    expires_at: datetime
    status: Literal["pending", "approved", "rejected", "expired", "cancelled"] = "pending"


class ApprovalConflict(ValueError):
    pass


class ApprovalBroker:
    def __init__(self, on_change=lambda: None, clock=time.monotonic):
        self.history: list[Approval] = []
        self.changed = asyncio.Event()
        self.on_change, self.clock = on_change, clock
        self.current: Approval | None = None
        self.future = None
        self.deadline = None
        self.closed = False

    def _notify(self):
        self.changed.set()
        self.on_change()

    def _resolve(self, decision: Decision):
        approval = self.current
        if approval is not None and approval.status == "pending":
            approval.status = decision
            if self.future is not None and not self.future.done():
                self.future.set_result({"approval_id": approval.id, "decision": decision, "repeats_approved": self.repeats(approval),
                                        "proposal": approval.proposal.model_dump(mode="json")})
            self.current = None
            self._notify()

    def repeats(self, approval: Approval) -> bool:
        """Same proposal already approved earlier in this session: the change may already be in the cart."""
        return any(entry is not approval and entry.status == "approved" and entry.proposal == approval.proposal
                   for entry in self.history)

    def expire_due(self):
        if self.current and self.clock() >= self.deadline:
            self._resolve("expired")

    @property
    def pending(self):
        self.expire_due()
        return self.current

    async def request(self, proposal: CartProposal):
        if self.closed:
            return {"approval_id": None, "decision": "cancelled"}
        if self.pending:
            raise ApprovalConflict("Já existe uma aprovação pendente nesta sessão.")
        if len(self.history) >= 64:
            raise ApprovalConflict("Foi atingido o limite de propostas desta sessão.")
        now = datetime.now(timezone.utc)
        approval = Approval(id=uuid4().hex, proposal=proposal, created_at=now,
                            expires_at=now + timedelta(seconds=APPROVAL_SECONDS))
        self.history.append(approval)
        self.current = approval
        self.deadline = self.clock() + APPROVAL_SECONDS
        future = self.future = asyncio.get_running_loop().create_future()
        self._notify()
        try:
            try:
                return await asyncio.wait_for(asyncio.shield(future), APPROVAL_SECONDS)
            except TimeoutError:
                self._resolve("expired")
                return await future
        finally:
            # A disconnected/cancelled MCP call cannot leave an approvable proposal behind.
            if self.current is approval:
                self._resolve("cancelled")

    def decide(self, approval_id: str, approved: bool):
        self.expire_due()
        if not self.current or self.current.id != approval_id or self.closed:
            raise ApprovalConflict("A proposta não está pendente nesta sessão, já foi decidida ou expirou.")
        self._resolve("approved" if approved else "rejected")

    def cancel(self):
        self.closed = True
        self._resolve("cancelled")
        self.changed.set()
