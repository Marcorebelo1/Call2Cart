"""Canonical voice types — Iteration 1.

These dataclasses are the ONLY shapes the domain ever sees.
No LiveKit, Whisper, Ollama, Piper, Deepgram, OpenAI, or ElevenLabs
types may appear here. Adapters translate to/from these at the edge.

Why dataclasses and not SDK models: swapping faster-whisper -> Deepgram
must not touch agent logic. If Deepgram returns extra fields (e.g. rich
word timings) the adapter fills them; if faster-whisper lacks them it
passes None. Agent code handles None, never branches on provider name.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Word:
    """One timed word. Optional because free STT may not provide it."""

    text: str
    start_s: float | None = None
    end_s: float | None = None
    confidence: float | None = None


@dataclass(frozen=True)
class TranscriptEvent:
    """One STT output. Partials stream during speech, final ends the turn.

    Orchestrator shape assumes streaming (partials + final) even though
    faster-whisper is batch internally — its adapter EMULATES partials by
    buffering. Never downgrade this to batch-only because of a free model.
    """

    text: str
    is_final: bool
    lang: str | None = None  # e.g. "pt-BR", "en-US", "auto"
    confidence: float | None = None
    words: list[Word] | None = None


@dataclass(frozen=True)
class ChatMsg:
    """One LLM context message. OpenAI-compatible shape is canonical."""

    role: str  # "system" | "user" | "assistant" | "tool"
    content: str
    lang: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    """One callable tool, described as JSON Schema (Pydantic-generated later)."""

    name: str
    description: str
    parameters: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ToolCallRequest:
    """LLM asking to run a tool. Adapter must emit valid JSON args."""

    name: str
    arguments: dict = field(default_factory=dict)


@dataclass(frozen=True)
class LogicalVoice:
    """Logical voice id. Agent picks 'advisor-female-1'; the TTS adapter
    maps it to a physical voice (Piper model today, ElevenLabs id tomorrow)."""

    id: str = "advisor-female-1"
    lang: str | None = None
