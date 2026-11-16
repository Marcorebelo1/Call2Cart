import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from api.agent import router
from api.speech import router as speech_router
from api.codex import router as codex_router, internal_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Uma única tarefa de browser por processo do backend.
    app.state.agent_lock = asyncio.Lock()
    app.state.agent_jobs = {}
    app.state.agent_task = None
    app.state.speech_task = None
    app.state.codex_lock = asyncio.Lock()
    app.state.codex_jobs = {}
    try:
        yield
    finally:
        codex_tasks = []
        for job in app.state.codex_jobs.values():
            if job.task and not job.task.done():
                job.cancel.set()
                job.approvals.cancel()
                codex_tasks.append(job.task)
        if codex_tasks:
            await asyncio.gather(*codex_tasks, return_exceptions=True)
        task = app.state.agent_task
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="Call2Cart", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.include_router(speech_router)
app.include_router(codex_router)
app.include_router(internal_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
