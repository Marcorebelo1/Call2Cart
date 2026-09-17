"""Application-owned provider contracts — Iteration 1 (Option B).

These 4 Protocols ARE the abstraction boundary. Everything above
(agent logic, FastAPI domain) depends on these, never on SDKs.
Everything below (FasterWhisperSTT, OllamaLLM, PiperTTS, E5...) implements them.

Rules enforced from day one:
1. Thin + capability-oriented. No generic framework, no registries.
2. Streaming assumed (transcribe/synthesize/generate stream). Free adapters
   emulate it; orchestrator never drops to batch because a free model is batch.
3. Parallel tool calling stays in the interface; weak adapters serialize INSIDE.
4. No provider-specific types leak out (all SDK imports stay in implementations/).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol

from .types import ChatMsg, LogicalVoice, ToolCallRequest, ToolSpec, TranscriptEvent


class STTProvider(Protocol):
    """Speech -> text. Canonical: streams partials then a final."""

    async def transcribe(
        self, audio: AsyncIterator[bytes], lang_hint: str = "auto"
    ) -> AsyncIterator[TranscriptEvent]:
        """Yield TranscriptEvent(partial...)* then one with is_final=True."""
        ...


class LLMProvider(Protocol):
    """Text + tools -> text/tool-calls. Canonical: OpenAI-compatible streaming."""

    async def complete(
        self,
        messages: list[ChatMsg],
        tools: list[ToolSpec] | None = None,
        lang: str = "auto",
    ) -> AsyncIterator[str | ToolCallRequest]:
        """Yield text deltas (str) and/or ToolCallRequest, then stop."""
        ...


class TTSProvider(Protocol):
    """Text -> audio. Canonical: streaming synthesis with logical voices."""

    async def synthesize(
        self, text: AsyncIterator[str], voice: LogicalVoice
    ) -> AsyncIterator[bytes]:
        """Yield PCM/Opus audio chunks (exact codec fixed in bridge phase)."""
        ...


class EmbeddingProvider(Protocol):
    """Text -> vectors for pgvector. Dim recorded so models can change."""

    @property
    def model_id(self) -> str:
        """e.g. 'multilingual-e5-small'. Stored alongside vectors in DB."""
        ...

    @property
    def dim(self) -> int:
        """Vector length, e.g. 384. Schema must not hard-code one value."""
        ...

    def embed(self, texts: list[str]) -> list[list[float]]:
        ...
