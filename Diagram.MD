                    Mechanicall

CLIENTE
   │
   │ fala
   ▼
┌──────────────────────┐
│       LiveKit        │
│ WebRTC / áudio       │
│ sessões / turnos     │
│ interrupções         │
└──────────┬───────────┘
           │ áudio
           ▼
┌──────────────────────┐
│         STT          │
│ faster-whisper       │
│                      │
│ áudio → texto        │
└──────────┬───────────┘
           │
           ▼
┌─────────────────────────────────────┐
│              AI AGENT               │
│                                     │
│ conversa                            │
│ estado                              │
│ raciocínio                          │
│ políticas                           │
│ tool calling                        │
│ RAG                                 │
└───────┬───────────┬───────────┬─────┘
        │           │           │
        ▼           ▼           ▼
      Tools         RAG       Policies
        │           │
        ▼           ▼
     FastAPI    pgvector
        │
        ▼
    PostgreSQL
        │
        │
        └──── informação real
             
           AI Agent
               │ texto
               ▼
┌──────────────────────┐
│         TTS          │
│       Piper          │
│                      │
│ texto → áudio        │
└──────────┬───────────┘
           │
           ▼
        LiveKit
           │
           ▼
        CLIENTE