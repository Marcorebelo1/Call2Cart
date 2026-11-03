"""Limites de entrada e erros de transcrição tratados pela API."""

MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_AUDIO_SECONDS = 31  # Margem para o fecho do ficheiro gravado durante 30 s.


class SpeechInputError(ValueError):
    pass


class SpeechNotReady(RuntimeError):
    pass
