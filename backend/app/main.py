"""Backend entrypoint — Iteration 1: health only.

Why this exists now: proves FastAPI boots and gives the frontend/
voice-agent something to ping before any DB, tools, or RAG exist.
DB, domains, tools arrive in later phases (see PROJECT_CONTEXT.md §19).
"""

from fastapi import FastAPI

app = FastAPI(title="Mechanicall API", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe used by Docker, tests, and learners."""
    return {"status": "ok"}
