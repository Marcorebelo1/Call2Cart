"""Contract shape test — no audio/models needed.

Proves a fake adapter can satisfy our Protocols. Every real adapter
(faster-whisper, Deepgram, Ollama, OpenAI, Piper, Cartesia...) must pass
the same shape when it arrives. Run: pytest -q
"""

from collections.abc import AsyncIterator

from agent.contracts import EmbeddingProvider
from agent.types import TranscriptEvent


class FakeSTT:
    async def transcribe(
        self, audio: AsyncIterator[bytes], lang_hint: str = "auto"
    ) -> AsyncIterator[TranscriptEvent]:
        yield TranscriptEvent(text="ola", is_final=False, lang="pt-BR")
        yield TranscriptEvent(text="ola, preciso marcar revisao", is_final=True, lang="pt-BR")


def test_fake_stt_shape():
    import asyncio

    async def empty() -> AsyncIterator[bytes]:
        if False:
            yield b""

    async def collect():
        return [e async for e in FakeSTT().transcribe(empty())]

    events = asyncio.run(collect())
    assert events[-1].is_final is True
    assert events[0].is_final is False


def test_embedding_contract_shape():
    class FakeE5:
        model_id = "multilingual-e5-small"
        dim = 384

        def embed(self, texts: list[str]) -> list[list[float]]:
            return [[0.0] * self.dim for _ in texts]

    fake: EmbeddingProvider = FakeE5()  # structural typing check
    assert fake.dim == 384
    assert len(fake.embed(["ola", "hello"])) == 2
