"""Transcrição local com Parakeet TDT 0.6B v3 ONNX INT8."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path

from speech.contract import MAX_AUDIO_BYTES, MAX_AUDIO_SECONDS, SpeechInputError, SpeechNotReady


MODEL_DIR = Path(__file__).resolve().parents[1] / ".models" / "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"


@lru_cache(maxsize=1)
def get_recognizer():
    encoder = MODEL_DIR / "encoder.int8.onnx"
    decoder = MODEL_DIR / "decoder.int8.onnx"
    joiner = MODEL_DIR / "joiner.int8.onnx"
    tokens = MODEL_DIR / "tokens.txt"
    if not all(path.is_file() for path in (encoder, decoder, joiner, tokens)):
        raise SpeechNotReady("Faltam os ficheiros locais do modelo Parakeet.")

    try:
        from sherpa_onnx import OfflineRecognizer

        return OfflineRecognizer.from_transducer(
            encoder=str(encoder), decoder=str(decoder), joiner=str(joiner), tokens=str(tokens),
            model_type="nemo_transducer", provider="cpu", num_threads=4,
        )
    except Exception as error:
        raise SpeechNotReady("Não foi possível carregar o modelo Parakeet.") from error


def decode_recording(audio: bytes):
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
    return samples


def transcribe_parakeet(audio: bytes) -> str:
    samples = decode_recording(audio)
    recognizer = get_recognizer()
    stream = recognizer.create_stream()
    stream.accept_waveform(16000, samples)
    recognizer.decode_stream(stream)
    text = stream.result.text.strip()
    if not text:
        raise SpeechInputError("Não foi detetada fala. Tenta novamente num local mais silencioso.")
    return text
