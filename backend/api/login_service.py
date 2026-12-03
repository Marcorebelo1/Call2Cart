"""Serviço de login pelo agente: processo separado, só HTTPS.

    cd backend
    .\\.venv\\Scripts\\python.exe -m api.login_service

Separate from the shopping backend (api.main) on purpose: nothing here changes
the sessions, agents or MCP server used by the benchmarks. It shares the API
token and the persistent browser profile; the profile lock and Chromium itself
refuse a login and a shopping task on the same profile at the same time.

The credentials arrive over HTTPS (local mkcert certificate), live in memory
for one login only and reach the browser through the login MCP server. The
model never receives them, and the summary log has them removed.
"""

import asyncio
import os
import re
import secrets
import sys
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from agents.base import AgentError
from agents.llm.ollama import DEFAULT_URL, OllamaClient
from agents.login.agent import LoginAgent, LoginOutcome
from agents.login.config import LoginConfig, load_config
from agents.login.values import LoginValues
from agents.settings import Settings
from api.auth import authorize
from mcp_server.browser.profile import ProfileBusy, ProfileLease, profile_directory
from mcp_server.launch import BACKEND
from sessions.redaction import Redactor


DEFAULT_PORT = 8443
TLS_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Call2Cart" / "tls"
LOG_DIR = BACKEND / "logs" / "login"
MAX_KEPT = 8
FINAL = {"logged_in", "already_logged_in", "not_confirmed", "failed", "cancelled"}


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store_url: str = Field(min_length=8, max_length=300)
    identifier: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("store_url")
    @classmethod
    def public_https(cls, value: str) -> str:
        value = value.strip()
        url = urlsplit(value)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("O endereço da loja tem de começar por https://")
        return value

    @field_validator("identifier")
    @classmethod
    def trimmed(cls, value: str) -> str:
        return value.strip()


class CodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=20)


class LoginJob:
    def __init__(self, request: LoginRequest, config: LoginConfig):
        self.id = secrets.token_urlsafe(12)
        self.store_url, self.config = request.store_url, config
        self.values: LoginValues | None = LoginValues(request.identifier, request.password)
        self.state = "running"                 # running | waiting | finished
        self.waiting: str | None = None        # code | human_check
        self.reason = ""
        self.result: LoginOutcome | None = None
        self.steps: list[dict] = []
        self.agent: LoginAgent | None = None
        self.task: asyncio.Task | None = None
        self.answered = asyncio.Event()
        self.answer = False
        self.cancelled = False
        self.started = datetime.now()
        self.error_code: str | None = None

    def public(self) -> dict:
        last = self.steps[-1] if self.steps else None
        return {"id": self.id, "state": self.state, "waiting": self.waiting, "reason": self.reason,
                "activity": f"{last['tool']} {last['detail']}".strip() if last else "A iniciar o browser",
                "steps": len(self.steps),
                "result": {"status": self.result.status, "message": self.result.message} if self.result else None}

    async def ask_person(self, kind: str, reason: str) -> bool:
        if self.cancelled or kind not in {"code", "human_check"}:
            return False
        self.answered.clear()
        self.answer = False
        self.state, self.waiting, self.reason = "waiting", kind, reason
        try:
            await asyncio.wait_for(self.answered.wait(), self.config.person_timeout)
        except TimeoutError:
            pass
        finally:
            self.state, self.waiting, self.reason = ("finished" if self.result else "running"), None, ""
        return self.answer and not self.cancelled

    def respond(self, answer: bool):
        self.answer = answer
        self.answered.set()

    def cancel(self):
        self.cancelled = True
        self.respond(False)
        if self.agent:
            self.agent.cancel()


def tls_files() -> tuple[Path, Path]:
    cert = Path(os.environ.get("CALL2CART_LOGIN_CERT") or TLS_DIR / "login.pem")
    key = Path(os.environ.get("CALL2CART_LOGIN_KEY") or TLS_DIR / "login-key.pem")
    return cert, key


def mcp_command(store_url: str, settings: Settings) -> list[str]:
    command = [sys.executable, "-m", "mcp_server.login.server", "--store-url", store_url,
               "--profile-dir", str(profile_directory(settings.browser_profile_dir))]
    if settings.playwright_cli:
        cli = Path(settings.playwright_cli).resolve()
        if not cli.is_file():
            raise AgentError("configuration", "O Playwright MCP configurado não foi encontrado.")
        command += ["--playwright-cli", str(cli)]
    return command


async def run_login(job: LoginJob, lock: asyncio.Lock, settings: Settings):
    start = monotonic()
    llm = None
    try:
        with ProfileLease(profile_directory(settings.browser_profile_dir)):
            config = job.config
            llm = OllamaClient(config.model, base_url=os.environ.get("CALL2CART_OLLAMA_URL", DEFAULT_URL),
                               context_tokens=config.context_tokens, think=config.think,
                               temperature=config.temperature, timeout=config.task_timeout)
            job.agent = LoginAgent(llm, mcp_command(job.store_url, settings), job.values, job.ask_person,
                                   max_tool_calls=config.max_tool_calls, task_timeout=config.task_timeout,
                                   startup_timeout=settings.startup_timeout, on_step=job.steps.append)
            if job.cancelled:
                job.agent.cancel()
            job.result = await job.agent.run(job.store_url)
    except ProfileBusy:
        job.error_code = "profile_busy"
        job.result = LoginOutcome("failed", "O perfil do browser está ocupado por outra tarefa. Espera que termine.")
    except AgentError as error:
        job.error_code = error.code
        job.result = LoginOutcome("cancelled" if job.cancelled else "failed", str(error),
                                  job.agent.evidence() if job.agent else {})
    except Exception as error:  # Never leave the app polling a login that died.
        job.error_code = type(error).__name__
        job.result = LoginOutcome("failed", "O login terminou com um erro inesperado.")
    finally:
        if job.cancelled and job.result and job.result.status not in {"cancelled"}:
            job.result = LoginOutcome("cancelled", "Login cancelado.", job.result.evidence)
        if llm:
            with suppress(Exception):
                await llm.aclose()
        job.state, job.waiting = "finished", None
        with suppress(Exception):
            write_log(job, monotonic() - start)
        job.values = None  # Nothing of the credentials outlives the login.
        lock.release()


def write_log(job: LoginJob, seconds: float):
    """A short local summary; the values, emails, tokens and login URLs are removed."""
    redactor = Redactor(secrets=job.values.secrets() if job.values else ())
    result = job.result or LoginOutcome("failed", "")
    waited = job.agent.waited if job.agent else 0
    metrics = job.agent.metrics if job.agent else {}
    lines = [f"# Login {job.started:%Y-%m-%d %H:%M:%S}", "",
             f"- Loja: {urlsplit(job.store_url).hostname}",
             f"- Modelo: {job.config.model}",
             f"- Estado: {result.status}" + (f" ({job.error_code})" if job.error_code else ""),
             f"- Mensagem: {result.message}",
             f"- Evidência: {result.evidence}",
             f"- Duração: {seconds:.0f} s (à espera da pessoa: {waited:.0f} s)",
             f"- Chamadas ao modelo: {metrics.get('llm_calls', 0)}, tokens {metrics.get('prompt_tokens', 0)}"
             f" + {metrics.get('output_tokens', 0)}", "", "## Passos", ""]
    for number, step in enumerate(job.steps, 1):
        mark = "ok" if step["ok"] else "erro"
        lines.append(f"{number}. {step['tool']} [{mark}, {step['duration_ms']} ms] {step['detail']}".rstrip())
    folder = LOG_DIR / f"{job.started:%Y-%m-%d}"
    folder.mkdir(parents=True, exist_ok=True)
    text = redactor.text("\n".join(lines) + "\n")
    (folder / f"{job.started:%H-%M-%S}_{job.id}.md").write_text(text, encoding="utf-8")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.login_lock = asyncio.Lock()
    app.state.login_jobs = {}
    try:
        yield
    finally:
        running = [job for job in app.state.login_jobs.values() if job.task and not job.task.done()]
        for job in running:
            job.cancel()
        if running:
            await asyncio.gather(*(job.task for job in running), return_exceptions=True)


app = FastAPI(title="Call2Cart Login", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def find_job(request: Request, login_id: str) -> LoginJob:
    job = request.app.state.login_jobs.get(login_id)
    if job is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Login indisponível."})
    return job


@app.post("/login/sessions", status_code=202, dependencies=[Depends(authorize)])
async def start(body: LoginRequest, request: Request):
    state = request.app.state
    if request.url.scheme != "https":
        raise HTTPException(400, detail={"code": "https_required", "message": "O login só aceita ligações HTTPS."})
    if state.login_lock.locked():
        raise HTTPException(409, detail={"code": "login_busy", "message": "Já está um login a decorrer."})
    try:
        settings, config = Settings.from_env(), load_config()
    except (OSError, ValueError) as error:
        raise HTTPException(503, detail={"code": "configuration", "message": "Configuração do login inválida."}) from error
    if settings.browser_mode != "persistent":
        raise HTTPException(409, detail={"code": "not_persistent", "message":
                                         "O login precisa do perfil persistente (CALL2CART_BROWSER_MODE=persistent)."})
    await state.login_lock.acquire()
    job = LoginJob(body, config)
    if len(state.login_jobs) >= MAX_KEPT:
        del state.login_jobs[next(iter(state.login_jobs))]
    state.login_jobs[job.id] = job
    job.task = asyncio.create_task(run_login(job, state.login_lock, settings))
    return job.public()


@app.get("/login/sessions/{login_id}", dependencies=[Depends(authorize)])
async def progress(login_id: str, request: Request):
    return find_job(request, login_id).public()


@app.post("/login/sessions/{login_id}/code", dependencies=[Depends(authorize)])
async def send_code(login_id: str, body: CodeRequest, request: Request):
    job = find_job(request, login_id)
    if job.waiting != "code" or job.values is None:
        raise HTTPException(409, detail={"code": "not_waiting", "message": "O agente não está à espera de um código."})
    job.values.code = re.sub(r"\s+", "", body.code)
    job.respond(True)
    return job.public()


@app.post("/login/sessions/{login_id}/continue", dependencies=[Depends(authorize)])
async def human_check_done(login_id: str, request: Request):
    job = find_job(request, login_id)
    if job.waiting != "human_check":
        raise HTTPException(409, detail={"code": "not_waiting", "message": "O agente não está à espera da verificação."})
    job.respond(True)
    return job.public()


@app.post("/login/sessions/{login_id}/cancel", dependencies=[Depends(authorize)])
async def cancel(login_id: str, request: Request):
    job = find_job(request, login_id)
    if job.state != "finished":
        job.cancel()
    return job.public()


def main():
    import uvicorn
    env_file = BACKEND / ".env"
    cert, key = tls_files()
    if not cert.is_file() or not key.is_file():
        print("Falta o certificado HTTPS do login. Segue a secção \"Login pelo agente\" do README "
              f"(mkcert) ou define CALL2CART_LOGIN_CERT e CALL2CART_LOGIN_KEY.\nProcurado em: {cert.parent}")
        raise SystemExit(1)
    port = int(os.environ.get("CALL2CART_LOGIN_PORT") or DEFAULT_PORT)
    print(f"Serviço de login em https://0.0.0.0:{port} (só HTTPS). Ctrl+C para terminar.")
    uvicorn.run(app, host="0.0.0.0", port=port, workers=1, ssl_certfile=str(cert), ssl_keyfile=str(key),
                env_file=str(env_file) if env_file.is_file() else None)


if __name__ == "__main__":
    main()
