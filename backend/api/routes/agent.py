"""Rotas do agente: modelos disponíveis, sessões, cancelamento e decisões de aprovação."""

import asyncio
import ipaddress
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from agents.registry import find_model, load_models
from agents.settings import Settings
from api.auth import authorize
from approvals import ApprovalConflict, CartProposal
from sessions.models import Progress
from sessions.run import Job, run_job


router = APIRouter(prefix="/agent", tags=["Agente"], dependencies=[Depends(authorize)])
internal_router = APIRouter(prefix="/_internal/cart", include_in_schema=False)
MAX_KEPT_JOBS = 32


class ModelInfo(BaseModel):
    id: str
    label: str
    kind: str


class AgentQuery(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    text: str = Field(min_length=1, max_length=2000)
    # Omitted: the first model of models.toml.
    model: str | None = Field(default=None, min_length=1, max_length=120)


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: StrictBool


def configured_models():
    try:
        return load_models()
    except (OSError, ValueError, KeyError) as error:
        raise HTTPException(503, detail={"code": "models_configuration", "message": "Configuração de modelos inválida."}) from error


@router.get("/models", response_model=list[ModelInfo])
async def models():
    return [model.public() for model in configured_models()]


@router.post("/sessions", status_code=202, response_model=Progress)
async def start(body: AgentQuery, request: Request):
    state = request.app.state
    model = find_model(body.model, configured_models())
    if model is None:
        raise HTTPException(422, detail={"code": "unknown_model", "message": "O modelo escolhido não está disponível no backend."})
    if state.agent_lock.locked():
        raise HTTPException(409, detail={"code": "agent_busy", "message": "O agente está a executar outro pedido."})
    try:
        settings = Settings.from_env()
    except ValueError as error:
        raise HTTPException(503, detail={"code": "agent_configuration", "message": "Configuração do agente inválida."}) from error
    await state.agent_lock.acquire()
    job = Job(body.text, model)
    job.start_logging()
    job.internal_url = f"http://127.0.0.1:{request.scope['server'][1]}/_internal/cart/{job.id}/request"
    if len(state.agent_jobs) >= MAX_KEPT_JOBS:
        del state.agent_jobs[next(iter(state.agent_jobs))]
    state.agent_jobs[job.id] = job
    job.task = asyncio.create_task(run_job(job, state.agent_lock, settings))
    return job.progress()


def find_job(session_id: str, request: Request) -> Job:
    job = request.app.state.agent_jobs.get(session_id)
    if job is None:
        raise HTTPException(404, detail="Sessão indisponível.")
    return job


@router.get("/sessions/{session_id}", response_model=Progress)
async def progress(session_id: str, request: Request):
    return find_job(session_id, request).progress()


@router.post("/sessions/{session_id}/cancel", response_model=Progress)
async def cancel(session_id: str, request: Request):
    job = find_job(session_id, request)
    if job.status in {"running", "waiting_approval", "cancelling"}:
        if job.status != "cancelling" and job.log:
            job.log.step("Cancelamento pedido pela app")
        job.status = "cancelling"
        job.approvals.cancel()
        job.cancel.set()
    return job.progress()


@router.post("/sessions/{session_id}/approvals/{approval_id}/decision", response_model=Progress)
async def decide(session_id: str, approval_id: str, body: ApprovalDecision, request: Request):
    job = find_job(session_id, request)
    try:
        job.approvals.decide(approval_id, body.approved)
    except ApprovalConflict as error:
        raise HTTPException(409, detail={"code": "approval_not_pending", "message": str(error)}) from None
    return job.progress()


@internal_router.post("/{session_id}/request")
async def internal_approval(session_id: str, request: Request):
    # Do not trust forwarded headers; this route is never an app/public API.
    try:
        local = request.client and ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        local = False
    if "x-forwarded-for" in request.headers or "forwarded" in request.headers:
        local = False
    job = request.app.state.agent_jobs.get(session_id)
    authorization = request.headers.get("Authorization", "")
    supplied = authorization[7:] if authorization.startswith("Bearer ") else ""
    if not local or job is None or not secrets.compare_digest(supplied, job.approval_secret):
        raise HTTPException(404, detail="Indisponível.")
    if job.cancel.is_set() or job.result is not None or job.approvals.closed:
        raise HTTPException(410, detail="Execução terminada.")
    try:
        proposal = CartProposal.model_validate(await request.json())
    except (ValueError, TypeError):
        raise HTTPException(422, detail="Proposta inválida.") from None
    try:
        return await job.approvals.request(proposal)
    except ApprovalConflict as error:
        raise HTTPException(409, detail=str(error)) from None
