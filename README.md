# Mechanicall — AI Automotive Service Advisor



docker compose -f infra/docker-compose.yml down
docker compose -f infra/docker-compose.yml down

python main.py


Provider-agnostic realtime voice agent for automotive workshops.
Full product/architecture vision: see `PROJECT_CONTEXT.md` (single source of truth).

## Iteration 1 — foundation only (this commit)

Lean skeleton to push to GitHub. No STT/LLM/TTS logic yet.

```text
backend/      FastAPI skeleton (GET /health)
voice-agent/  App-owned provider Protocols + LiveKit bridge placeholder
frontend/     Placeholder (full Next.js comes in dashboard phase)
infra/        LiveKit self-hosted dev config
docker-compose.yml  postgres+pgvector + livekit (+ ollama commented for later)
```

## Quickstart (Windows + Docker Desktop + WSL2)

```powershell
Copy-Item .env.example .env
docker compose -f infra/docker-compose.yml up postgres livekit -d
docker compose -f infra/docker-compose.yml ps
```

Backend health (without Docker, for learning):

```powershell
cd backend
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e .[dev]
uvicorn app.main:app --reload --port 8000
# -> http://localhost:8000/health  {"status":"ok"}
```

## What goes where (Option B)

```text
backend/app/            domain + API (never imports livekit.* or provider SDKs)
voice-agent/agent/      provider contracts (Protocols) + pipeline skeleton
voice-agent/integrations/livekit/  ONLY place allowed to import livekit.agents.*
infra/                  docker + livekit.yaml (dev keys only)
```

Next iterations: one STT provider, one LLM provider, one TTS provider — each behind the contracts.
