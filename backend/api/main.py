import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.agent import router
from api.speech import router as speech_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Uma única tarefa de browser por processo do backend.
    app.state.agent_lock = asyncio.Lock()
    app.state.speech_task = None
    yield


app = FastAPI(title="Call2Cart", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.include_router(speech_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
