"""Áudio temporário em memória → texto português com faster-whisper."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path


MODEL_ROOT = Path(__file__).resolve().parents[1] / ".models"
MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_AUDIO_SECONDS = 31  # Margem para o fecho do ficheiro gravado durante 30 s.


class SpeechInputError(ValueError):
    pass


class SpeechNotReady(RuntimeError):
    pass


@lru_cache(maxsize=1)
def get_model():
    from faster_whisper import WhisperModel

    try:
        # Pedidos da app nunca iniciam downloads; prepara o modelo pelo comando abaixo.
        return WhisperModel("base", device="cpu", compute_type="int8", download_root=str(MODEL_ROOT),
                            local_files_only=True, cpu_threads=4, num_workers=1)
    except Exception as error:
        raise SpeechNotReady("Prepara o modelo com python -m speech.transcribe --download-model.") from error


def transcribe(audio: bytes) -> str:
    from faster_whisper.audio import decode_audio

    if not audio or len(audio) > MAX_AUDIO_BYTES:
        raise SpeechInputError("Envia uma gravação não vazia com até 2 MB.")
    try:
        samples = decode_audio(BytesIO(audio), sampling_rate=16000)
    except Exception as error:
        raise SpeechInputError("Não foi possível ler o áudio. Grava novamente.") from error
    duration = len(samples) / 16000
    if not 0.25 <= duration <= MAX_AUDIO_SECONDS:
        raise SpeechInputError("Grava entre um segundo e 30 segundos de fala.")
    segments, _ = get_model().transcribe(samples, language="pt", beam_size=3,
                                        vad_filter=True, condition_on_previous_text=False)
    # A inferência só acontece ao consumir o gerador de segmentos.
    text = " ".join(segment.text.strip() for segment in segments).strip()
    if not text:
        raise SpeechInputError("Não foi detetada fala. Tenta novamente num local mais silencioso.")
    return text


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Preparar o modelo STT local do Call2Cart.")
    parser.add_argument("--download-model", action="store_true", required=True)
    parser.parse_args()
    from faster_whisper import WhisperModel

    WhisperModel("base", device="cpu", compute_type="int8", download_root=str(MODEL_ROOT))
    print("Modelo base preparado em backend/.models. A transcrição pode funcionar sem Internet.")
