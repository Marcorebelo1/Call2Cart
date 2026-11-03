"""Recebe áudio limitado em memória e devolve um rascunho; nunca chama o agente."""

import asyncio
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from api.agent import authorize
from speech.contract import MAX_AUDIO_BYTES, SpeechInputError, SpeechNotReady
from speech.faster_whisper import transcribe
from speech.parakeet import transcribe_parakeet


router = APIRouter(prefix="/speech", tags=["Voz"])


class Transcript(BaseModel):
    text: str


@router.post("/transcribe", response_model=Transcript, dependencies=[Depends(authorize)])
async def speech_to_text(request: Request) -> Transcript:
    """Corpo binário audio/mp4 (M4A), audio/wav ou audio/mpeg; máximo 2 MB e 30 s."""
    return await transcribe_request(
        request, transcribe, "Prepara o modelo STT no PC com python -m speech.faster_whisper --download-model."
    )


@router.post("/transcribe/parakeet", response_model=Transcript, dependencies=[Depends(authorize)])
async def speech_to_text_parakeet(request: Request) -> Transcript:
    """Transcreve M4A, WAV ou MP3 com o modelo local Parakeet v3."""
    return await transcribe_request(
        request, transcribe_parakeet, "Prepara o modelo Parakeet no PC seguindo o README."
    )


async def transcribe_request(
    request: Request, transcriber: Callable[[bytes], str], not_ready_message: str
) -> Transcript:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in {"audio/mp4", "audio/x-m4a", "audio/m4a", "audio/wav", "audio/x-wav", "audio/mpeg"}:
        raise HTTPException(415, detail={"code": "audio_type", "message": "Envia áudio M4A, WAV ou MP3."})
    # Inclui o trabalho que ainda corre numa thread após timeout/desconexão HTTP.
    task = request.app.state.speech_task
    if task is not None and not task.done():
        raise HTTPException(409, detail={"code": "speech_busy", "message": "Já existe uma transcrição em curso. Tenta mais tarde."})
    audio = bytearray()
    try:
        async with asyncio.timeout(15):
            async for chunk in request.stream():
                if len(audio) + len(chunk) > MAX_AUDIO_BYTES:
                    raise HTTPException(413, detail={"code": "audio_size", "message": "A gravação excede 2 MB."})
                audio.extend(chunk)
    except TimeoutError as error:
        raise HTTPException(408, detail={"code": "upload_timeout", "message": "O envio do áudio demorou demasiado."}) from error
    if not audio:
        raise HTTPException(422, detail={"code": "empty_audio", "message": "A gravação está vazia."})
    # Outro upload pode ter terminado enquanto este estava a chegar.
    task = request.app.state.speech_task
    if task is not None and not task.done():
        raise HTTPException(409, detail={"code": "speech_busy", "message": "Já existe uma transcrição em curso. Tenta mais tarde."})
    task = asyncio.create_task(asyncio.to_thread(transcriber, bytes(audio)))
    request.app.state.speech_task = task
    # Recolhe falhas mesmo se o cliente sair; não escreve o áudio nem o texto em logs.
    def finished_transcription(finished):
        if not finished.cancelled():
            finished.exception()
        if request.app.state.speech_task is finished:
            request.app.state.speech_task = None

    task.add_done_callback(finished_transcription)
    try:
        return Transcript(text=await asyncio.wait_for(asyncio.shield(task), timeout=120))
    except SpeechInputError as error:
        raise HTTPException(422, detail={"code": "invalid_audio", "message": str(error)}) from error
    except SpeechNotReady as error:
        raise HTTPException(503, detail={"code": "speech_not_ready", "message": not_ready_message}) from error
    except TimeoutError as error:
        raise HTTPException(504, detail={"code": "speech_timeout", "message": "A transcrição excedeu o tempo disponível. Pode ainda estar a terminar no PC."}) from error
    except Exception as error:
        raise HTTPException(502, detail={"code": "speech_failed", "message": "Não foi possível transcrever a gravação."}) from error
