"""Voice-agent entrypoint — Iteration 1 placeholder.

Phase 3 wires: load provider choice from env -> build adapter ->
pass into integrations.livekit.bridge.run(). No provider imports here.
"""

from __future__ import annotations

import os


def provider_selection() -> dict[str, str]:
    """Show the ONLY way providers are chosen: env vars, never code branches."""
    return {
        "STT_PROVIDER": os.getenv("STT_PROVIDER", "faster_whisper"),
        "LLM_PROVIDER": os.getenv("LLM_PROVIDER", "ollama"),
        "TTS_PROVIDER": os.getenv("TTS_PROVIDER", "piper"),
        "EMBEDDING_PROVIDER": os.getenv("EMBEDDING_PROVIDER", "e5"),
    }


if __name__ == "__main__":
    print(provider_selection())
    print("Bridge not wired yet (Phase 3). Contracts only in this iteration.")
