"""Entrada HTTP para tarefas textuais de leitura e pesquisa."""

import asyncio
import logging
import os
from secrets import compare_digest
from typing import Annotated, Literal
from urllib.error import URLError
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from agent.artifacts import record_run
from agent.orchestrator import run
from agent.session import Activity, SessionReport, SessionSummary
from llm.ollama_client import MODEL


router = APIRouter(prefix="/agent", tags=["Agente"])
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger("agent")


class AgentQuery(BaseModel):
    # Recusa pedidos vazios, demasiado longos e campos que não pertencem ao contrato.
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    text: str = Field(min_length=1, max_length=500, examples=["Procura leite meio-gordo no Continente."])
    mode: Literal["read", "search", "cart"] = "search"


class AgentAnswer(BaseModel):
    run_id: str
    status: Literal["completed"] = "completed"
    answer: str
    session: SessionSummary


class SessionProgress(BaseModel):
    id: str
    status: Literal["running", "cancelling", "completed", "error", "cancelled"]
    operations: list[Activity]
    session: SessionSummary | None = None
    run_id: str | None = None


class AgentJob:
    def __init__(self, text: str):
        self.id = uuid4().hex
        self.report = SessionReport(text, live=True)
        self.result: SessionSummary | None = None
        self.run_id: str | None = None
        self.started = False
        self.cancel_requested = False

    def progress(self) -> SessionProgress:
        status = self.result.status if self.result else "cancelling" if self.cancel_requested else "running"
        return SessionProgress(id=self.id, status=status,
                               operations=self.report.operations, session=self.result, run_id=self.run_id)


def authorize(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> None:
    # O token só existe no ambiente do backend; nunca segue para o modelo ou para o log.
    token = os.environ.get("CALL2CART_API_TOKEN", "")
    if not token:
        raise HTTPException(503, detail={"code": "not_configured", "message": "Configura CALL2CART_API_TOKEN no backend."})
    if credentials is None or not compare_digest(credentials.credentials.encode(), token.encode()):
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Token de acesso inválido ou ausente."},
                            headers={"WWW-Authenticate": "Bearer"})


def is_timeout(error: BaseException) -> bool:
    # Os contextos MCP podem embrulhar a falha original num ExceptionGroup.
    if isinstance(error, BaseExceptionGroup):
        return any(is_timeout(cause) for cause in error.exceptions)
    if isinstance(error, URLError) and isinstance(error.reason, BaseException):
        return is_timeout(error.reason)
    return isinstance(error, TimeoutError)


@router.post("/query", response_model=AgentAnswer, dependencies=[Depends(authorize)])
async def query(body: AgentQuery, request: Request) -> AgentAnswer:
    """Executa uma tarefa no Continente e espera pela resposta final do agente."""
    lock: asyncio.Lock = request.app.state.agent_lock
    # Não cria uma fila: um segundo pedido deve tentar novamente mais tarde.
    if lock.locked():
        raise HTTPException(409, detail={"code": "agent_busy", "message": "O agente está a executar outro pedido."})
    async with lock:
        return await execute(body, SessionReport(body.text))


async def execute(body: AgentQuery, report: SessionReport, job: AgentJob | None = None) -> AgentAnswer:
    run_id = None
    session_id = job.id if job else None
    try:
        with record_run("agent_query", logger, request=body.text, mode=body.mode,
                        model=MODEL) as run_dir:
            run_id = run_dir.name
            if job:
                job.run_id = run_id
            options = {"allow_cart": True} if body.mode == "cart" else {}
            answer = await run(body.text, search=body.mode != "read", artifacts_dir=run_dir, report=report, **options)
        return AgentAnswer(run_id=run_id, answer=answer,
                           session=report.finish(session_id or run_id, "completed", answer))
    except Exception as error:
        timed_out = is_timeout(error)
        message = "O agente excedeu o tempo disponível." if timed_out else "Não foi possível concluir o pedido."
        summary_id = session_id or run_id
        raise HTTPException(504 if timed_out else 502, detail={
            "code": "agent_timeout" if timed_out else "agent_failed",
            "message": message,
            "run_id": run_id,
            "session": report.finish(summary_id, "error", message).model_dump(mode="json") if summary_id else None,
        }) from error


async def run_job(body: AgentQuery, job: AgentJob, lock: asyncio.Lock) -> None:
    job.started = True
    try:
        if not job.cancel_requested:
            result = await execute(body, job.report, job)
            job.result, job.run_id = result.session, result.run_id
    except HTTPException as error:
        job.result = SessionSummary.model_validate(error.detail["session"])
        job.run_id = error.detail["run_id"]
    finally:
        if job.cancel_requested:
            job.result = job.report.finish(job.id, "cancelled", "O pedido foi cancelado.")
        lock.release()


@router.post("/sessions", status_code=202, dependencies=[Depends(authorize)])
async def start_session(body: AgentQuery, request: Request) -> SessionProgress:
    state = request.app.state
    lock: asyncio.Lock = state.agent_lock
    if lock.locked():
        raise HTTPException(409, detail={"code": "agent_busy", "message": "O agente está a executar outro pedido."})
    await lock.acquire()
    job = AgentJob(body.text)
    if len(state.agent_jobs) >= 32:
        del state.agent_jobs[next(iter(state.agent_jobs))]
    state.agent_jobs[job.id] = job
    state.agent_task = asyncio.create_task(run_job(body, job, lock))
    return job.progress()


@router.get("/sessions/{session_id}", dependencies=[Depends(authorize)])
async def session_progress(session_id: str, request: Request) -> SessionProgress:
    job = request.app.state.agent_jobs.get(session_id)
    if job is None:
        raise HTTPException(404, detail="Sessão indisponível.")
    return job.progress()


@router.post("/sessions/{session_id}/cancel", dependencies=[Depends(authorize)])
async def cancel_session(session_id: str, request: Request) -> SessionProgress:
    state = request.app.state
    job = state.agent_jobs.get(session_id)
    if job is None:
        raise HTTPException(404, detail="Sessão indisponível.")
    if job.result is None and not job.cancel_requested:
        job.cancel_requested = True
        if job.started:
            state.agent_task.cancel()
    return job.progress()
