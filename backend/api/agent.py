"""Entrada HTTP para tarefas textuais de leitura e pesquisa."""

import asyncio
import logging
import os
from secrets import compare_digest
from typing import Annotated, Literal
from urllib.error import URLError

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from agent.artifacts import record_run
from agent.orchestrator import run
from agent.session import SessionReport, SessionSummary


router = APIRouter(prefix="/agent", tags=["Agente"])
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger("agent")


class AgentQuery(BaseModel):
    # Recusa pedidos vazios, demasiado longos e campos que não pertencem ao contrato.
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    text: str = Field(min_length=1, max_length=500, examples=["Procura leite meio-gordo no Continente."])
    mode: Literal["read", "search"] = "search"


class AgentAnswer(BaseModel):
    run_id: str
    status: Literal["completed"] = "completed"
    answer: str
    session: SessionSummary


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
        run_id = None
        report = SessionReport(body.text)
        try:
            # O mesmo gestor produz agent.md e debug/ para API e smoke tests.
            with record_run("agent_query", logger, request=body.text, mode=body.mode,
                            model="qwen3:8b") as run_dir:
                run_id = run_dir.name
                answer = await run(body.text, search=body.mode == "search", artifacts_dir=run_dir, report=report)
            return AgentAnswer(run_id=run_id, answer=answer,
                               session=report.finish(run_id, "completed", answer))
        except Exception as error:
            # O traceback fica no debug local; o cliente recebe apenas um erro estável.
            timed_out = is_timeout(error)
            message = "O agente excedeu o tempo disponível." if timed_out else "Não foi possível concluir o pedido."
            raise HTTPException(504 if timed_out else 502, detail={
                "code": "agent_timeout" if timed_out else "agent_failed",
                "message": message,
                "run_id": run_id,
                "session": report.finish(run_id, "error", message).model_dump(mode="json") if run_id else None,
            }) from error
