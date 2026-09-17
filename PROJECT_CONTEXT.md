# Project Context — AI Automotive Service Advisor

I want to build a portfolio-quality AI Engineering project centered around a **real-time AI voice agent for automotive workshops**.

The project should not be treated as a simple chatbot or FAQ assistant. The goal is to create a realistic **AI Automotive Service Advisor** capable of answering customer calls, holding natural conversations, retrieving technical and business knowledge, interacting with structured workshop data, performing actions through tools, and escalating situations to a human when appropriate.

The project should demonstrate real AI engineering concepts such as:

* Real-time voice AI
* Streaming audio
* Speech-to-text
* LLM-based conversational reasoning
* Text-to-speech
* Tool/function calling
* Retrieval-Augmented Generation (RAG)
* Hybrid search
* Conversation state
* Structured data extraction
* Guardrails
* Human handoff
* Latency monitoring
* AI observability
* Backend/API architecture
* Database design
* Real-world workflows

The objective is also to make this project technically different from my previous AI work, which focused heavily on document processing, OCR, local LLM inference, structured extraction, semantic validation, and interoperability.

---

# 1. Product Idea

The application will simulate an automotive workshop where customers can speak directly with an AI assistant.

The AI should act like the workshop's **first-line service advisor**.

Example interactions:

### General information

Customer:

> "What time do you close today?"

The agent retrieves the workshop's business information and answers.

---

### Appointment request

Customer:

> "I'd like to book the 100,000 km service for my Peugeot 208."

The agent should:

1. Identify the vehicle.
2. Understand the required service.
3. Query available appointment slots.
4. Ask the customer for missing information.
5. Confirm the selected slot.
6. Create the appointment through a backend tool.

---

### Existing repair

Customer:

> "My BMW has been in your workshop since Tuesday. Is it ready?"

The agent should:

1. Identify the customer/vehicle.
2. Call a backend tool.
3. Retrieve the actual repair status from the database.
4. Explain the current state to the customer.

It must never invent a repair status.

---

### Technical assistance

Customer:

> "My Volkswagen Golf is losing power and the engine warning light came on."

The agent should hold a conversation and ask useful follow-up questions such as:

* When did the problem start?
* Is the warning light constant or flashing?
* Are there other warning lights?
* Does the problem occur during acceleration?
* Are there unusual sounds?
* Is the vehicle still driveable?

During the conversation, the agent should build structured context about the problem.

Example:

```json
{
  "vehicle": {
    "manufacturer": "Volkswagen",
    "model": "Golf",
    "year": 2017
  },
  "symptoms": [
    "loss of power",
    "engine warning light"
  ],
  "warning_light": {
    "type": "engine",
    "state": "constant"
  }
}
```

The agent can then retrieve relevant technical information from the workshop knowledge base.

The AI must **not pretend to provide a definitive mechanical diagnosis**.

It should communicate uncertainty appropriately and recommend professional inspection when necessary.

For example:

> "Those symptoms can have several causes, so they cannot be confirmed without diagnosing the vehicle. I can arrange an inspection for you."

---

# 2. Safety and Escalation

The system should distinguish between normal support requests and potentially safety-critical situations.

Examples:

* Red oil pressure warning
* Brake failure symptoms
* Severe overheating
* Smoke
* Fuel leaks
* Major steering problems

These situations should trigger predefined safety policies rather than allowing the LLM to freely improvise.

Possible outcomes include:

```text
continue conversation
recommend workshop inspection
recommend stopping the vehicle
transfer to human
create urgent service request
```

The AI should never claim certainty when the available information does not justify it.

Human escalation must be treated as a normal capability of the system, not as a failure.

---

# 3. High-Level Architecture

The architecture is provider-agnostic (Option B). It separates the following concerns:

```text
Application / Domain
        ↓
Application-owned provider contracts (Protocols)
        ↓
Infrastructure provider implementations
        ↓
LiveKit integration / bridge
        ↓
LiveKit realtime runtime
        ↓
WebRTC / SIP / audio
```

Concretely:

```text
                     ┌──────────────────────────┐
                     │         CLIENT           │
                     │                          │
                     │ Next.js web application │
                     │ Browser voice interface │
                     │ Admin dashboard         │
                     └────────────┬─────────────┘
                                  │
                                WebRTC
                                  │
                                  ▼
                     ┌──────────────────────────┐
                     │   LIVEKIT RUNTIME        │
                     │   (Agents + Server)      │
                     │                          │
                     │ Realtime media transport│
                     │ Audio tracks            │
                     │ Participant/session     │
                     │  lifecycle              │
                     │ Turn handling           │
                     │ Interruptions / barge-in│
                     │ Voice activity runtime  │
                     │ Future SIP/telephony    │
                     └────────────┬─────────────┘
                                  │
                     ┌────────────┴─────────────┐
                     │ LIVEKIT BRIDGE           │
                     │ (voice/livekit/)         │
                     │                          │
                     │ Adapts our providers to  │
                     │ LiveKit runtime. Only    │
                     │ place allowed to import  │
                     │ livekit.agents.*         │
                     └────────────┬─────────────┘
                                  │
                     ┌────────────┴─────────────┐
                     │ PROVIDER CONTRACTS       │
                     │ (application-owned)      │
                     │                          │
                     │ STTProvider              │
                     │ LLMProvider              │
                     │ TTSProvider              │
                     │ EmbeddingProvider        │
                     └────────────┬─────────────┘
                                  │
               ┌──────────────────┼──────────────────┐
               │                  │                  │
               ▼                  ▼                  ▼
         STT adapters       LLM adapters       TTS adapters
     FasterWhisperSTT        OllamaLLM           PiperTTS
     DeepgramSTT (later)     OpenAILLM (later)   EdgeTTS (optional dev)
                                                 ElevenLabs (later)
                                                 Cartesia (later)
                                  │
                                  ▼
                     ┌──────────────────────────┐
                     │        FASTAPI           │
                     │                          │
                     │ Application API          │
                    │ Business logic           │
                    │ Agent tools              │
                    │ RAG services             │
                    └────────────┬─────────────┘
                                 │
              ┌──────────────────┼──────────────────┐
              │                  │                  │
              ▼                  ▼                  ▼
          PostgreSQL          pgvector         External /
          structured DB       RAG vectors       internal tools
```

Later, telephone support will be added:

```text
Customer telephone
       │
       ▼
Telephony / SIP provider
       │
       ▼
LiveKit SIP
       │
       ▼
Same LiveKit Agent
```

The telephone layer should therefore be treated as another input channel rather than as the core application.

---

# 4. Voice Framework

The main real-time voice framework will be:

## LiveKit Agents

Primary language:

```text
Python
```

LiveKit Agents is the realtime voice runtime, NOT merely WebRTC transport.

It remains responsible for:

* Realtime media transport
* WebRTC
* Audio tracks
* Participant/session lifecycle
* Voice-agent execution/runtime
* Turn handling
* Interruptions / barge-in
* Voice activity related runtime behavior
* Browser communication
* Future SIP/telephone integration

However, LiveKit types must not leak into the domain/application layers.

The domain must not import `livekit.agents.*`, `deepgram.*`, `openai.*`, `elevenlabs.*`, `ollama.*`, etc. Those imports belong only inside the appropriate infrastructure/integration implementation (e.g. `infrastructure/providers/` and `voice/livekit/`).

Dependency direction:

```text
domain/
application/
        ↑
provider contracts (Protocols)
        ↑
infrastructure/providers/
        ↑
voice/livekit/ (bridge)
        ↑
LiveKit realtime runtime
```

The application-specific agent logic (conversation state, instructions, tool coordination, guardrails, workflows) is implemented by us against our own contracts. We do not want an architecture where most of the AI agent is hidden behind a managed voice-agent platform.

---

# 5. Voice AI Pipeline (provider-agnostic)

Use a modular pipeline with the same shape regardless of provider:

```text
Microphone
    ↓
LiveKit runtime (WebRTC / audio / turns / barge-in)
    ↓
STTProvider -> text
    ↓
LLMProvider (+ tools + RAG context) -> text
    ↓
TTSProvider -> audio
    ↓
LiveKit runtime
    ↓
Speaker
```

LOCAL baseline (default development stack, zero/low-cost):

```text
faster-whisper
    ↓
Ollama / Qwen (tool-calling capable)
    ↓
Piper (preferred local/offline baseline)
```

CLOUD pipeline (first-class future adapters):

```text
Deepgram
    ↓
OpenAI
    ↓
ElevenLabs or Cartesia
```

HYBRID pipelines must also be possible without changing domain logic, for example:

```text
Deepgram
    ↓
Ollama
    ↓
ElevenLabs
```

Edge-TTS may exist as an optional development provider, but the architecture must not depend on it.

This architecture is intentional.

We want individual visibility into:

* STT latency
* LLM latency (including time-to-first-token)
* Retrieval latency
* Tool latency
* TTS latency (including time-to-first-audio)
* Total response latency
* Provider + model used per turn

Provider selection happens through configuration/environment, not business-code changes (exact config mechanism decided later). Conceptually:

```text
STT_PROVIDER=faster_whisper | deepgram
LLM_PROVIDER=ollama | openai
TTS_PROVIDER=piper | edge_tts | elevenlabs | cartesia
EMBEDDING_PROVIDER=e5 | openai (optional later)
```

Do not build a complex registry/factory prematurely. Keep selection explicit and simple.

We may later implement an alternative pipeline using:

```text
OpenAI Realtime API
```

and compare it with the modular STT → LLM → TTS architecture.

This comparison could become part of the project's evaluation.

---

# 5A. Provider Contracts (application-owned)

Define small, application-owned interfaces/Protocols for:

* STTProvider
* LLMProvider
* TTSProvider
* EmbeddingProvider

Do NOT inherit from LiveKit STT/LLM/TTS classes as the primary application abstraction. Do NOT expose provider SDK models/types outside infrastructure modules.

Conceptually:

```python
class STTProvider(Protocol):
    ...

class LLMProvider(Protocol):
    ...

class TTSProvider(Protocol):
    ...

class EmbeddingProvider(Protocol):
    ...
```

Intended structure (do not implement all at once):

```text
STTProvider
├── FasterWhisperSTT (default dev)
└── DeepgramSTT (later)

LLMProvider
├── OllamaLLM / Qwen (default dev)
├── OpenAILLM (later)
└── GeminiLLM (optional later)

TTSProvider
├── PiperTTS (preferred local baseline)
├── EdgeTTS (optional dev only)
├── ElevenLabsTTS (later)
└── CartesiaTTS (later)

EmbeddingProvider
├── E5EmbeddingProvider (default)
└── OpenAIEmbeddingProvider (optional later)
```

Keep Protocols small and capability-oriented. Do not create an over-generic abstraction framework, factories, registries, or dependency layers unless genuinely needed.

Capabilities, not lowest common denominator: the common interfaces cover core needs (transcribe / streaming transcription, generate / streaming generation / tool calling, synthesize / streaming synthesis, embed query / embed documents), but provider-specific optimizations may stay inside the infrastructure adapter. Only implement capabilities when the current phase requires them.

---

# 6. Agent Responsibilities

The agent should primarily coordinate conversation and tools.

The LLM should NOT directly perform operations that belong to the application/backend.

The agent may have tools such as:

```python
search_business_knowledge()

search_technical_knowledge()

get_customer()

get_vehicle()

get_repair_status()

get_available_appointments()

create_appointment()

create_service_request()

update_service_request()

transfer_to_human()
```

The exact tool set can evolve during development.

Tool inputs and outputs should use strongly typed schemas wherever possible.

Use Pydantic models for structured data.

---

# 7. Two Knowledge Domains

The system should distinguish between two main knowledge bases.

## Business Knowledge

Examples:

* Workshop opening hours
* Available services
* General pricing policies
* Appointment rules
* Payment methods
* Vehicle drop-off procedures
* Replacement vehicle policies
* Warranty information
* Frequently asked questions

Example question:

> "Can I leave my car after 18:00?"

This should query business knowledge.

---

## Technical Automotive Knowledge

Examples:

* Mechanical components
* Common vehicle problems
* Symptoms
* Maintenance procedures
* Diagnostic procedures
* Warning lights
* Troubleshooting guides
* Manufacturer/model-specific information

Example:

> "My clutch slips when accelerating."

This should query technical automotive knowledge.

---

# 8. RAG Architecture

Avoid hiding the retrieval implementation behind a large framework initially.

Do NOT start with LangChain.

The first implementation should use:

```text
Python
PostgreSQL
pgvector
PostgreSQL full-text search where useful
sentence-transformers with a local multilingual E5 model
```

Initial embedding target is `multilingual-e5-small` (or another justified multilingual E5 model if testing shows a better option). It must support Portuguese and English. Store embeddings in PostgreSQL via pgvector with `model_id` + dimension recorded so the system can support another embedding provider later (e.g. OpenAI embeddings) without changing retrieval/business logic. The RAG implementation stays explicit and understandable.

The objective is to understand and control the retrieval pipeline.

Technical documents should contain useful metadata.

Example schema:

```text
technical_documents

id
title
manufacturer
model
generation
year_start
year_end
component
document_type
content
embedding
source
```

Retrieval should eventually support hybrid search:

```text
                    Query
                      │
        ┌─────────────┼──────────────┐
        │             │              │
        ▼             ▼              ▼
    Metadata        Vector       Full-text
    filtering      similarity      search
        │             │              │
        └─────────────┼──────────────┘
                      │
                      ▼
                 candidate set
                      │
                      ▼
                   reranking
                      │
                      ▼
               best passages
                      │
                      ▼
                     LLM
```

The first version does not need every component.

Start simple and evolve the retrieval architecture when justified.

---

# 9. Backend

Backend technology:

```text
Python
FastAPI
Pydantic
SQLAlchemy
Alembic
```

Responsibilities:

* REST API
* Workshop business logic
* Customer management
* Vehicle management
* Appointment management
* Repair order management
* Service requests
* Agent tool implementations
* Knowledge-base access
* Retrieval
* Call persistence
* Observability data

The backend should be designed as a maintainable application rather than a collection of scripts.

Potential structure:

```text
backend/
│
├── api/
│
├── domain/
│   ├── customers/
│   ├── vehicles/
│   ├── appointments/
│   ├── repairs/
│   └── calls/
│
├── agent/
│   ├── tools/
│   ├── prompts/
│   ├── policies/
│   └── schemas/
│
├── providers/
│   ├── contracts/ (STT/LLM/TTS/Embedding Protocols, app-owned)
│   └── implementations/ (SDKs isolated here only)
│
├── voice/
│   └── livekit/ (bridge to LiveKit runtime only)
│
├── rag/
│   ├── ingestion/
│   ├── retrieval/
│   ├── embeddings/
│   └── ranking/
│
├── services/
│
├── db/
│
├── core/
│
└── main.py
```

Do not follow this structure blindly.

Adapt it when implementation requirements justify a different organization.

---

# 10. Database

Use:

```text
PostgreSQL
+
pgvector
```

PostgreSQL should remain the main source of truth for structured application data.

Potential entities:

```text
customers

vehicles

appointments

services

repair_orders

service_requests

calls

call_messages

tool_calls

knowledge_documents

knowledge_chunks
```

Do not create every table immediately.

Only add them when required by the current development phase.

---

# 11. Frontend

Use:

```text
Next.js
TypeScript
Tailwind CSS
```

The frontend will eventually provide two main experiences.

## Customer voice interface

For initial development and testing:

```text
browser microphone
      ↓
LiveKit
      ↓
AI Agent
```

The browser interface should allow us to test the full voice agent before implementing telephone calls.

---

## Workshop Admin Dashboard

Eventually include:

```text
Dashboard

Calls

Call details

Customers

Vehicles

Appointments

Repairs

Service requests

Knowledge base

Agent configuration
```

A call detail page should make AI behavior observable.

For example:

```text
CALL #1842

Duration
04:31

Customer
João Silva

Vehicle
Volkswagen Golf 1.6 TDI — 2017

Intent
Technical problem


TRANSCRIPT

11:31:04 USER
"My car is losing power."

11:31:07 AGENT
"Did any warning light appear?"


AGENT ACTIVITY

11:31:12 get_vehicle()              21ms
11:31:13 search_technical_knowledge 43ms
11:31:14 classify_urgency()         12ms
11:31:20 create_service_request()   31ms


RETRIEVED KNOWLEDGE

0.91 VW Golf Mk7 — Engine Management
0.86 Loss of Power Diagnostic Procedure
0.79 DPF Troubleshooting
```

Observability is an important part of the project.

We want to be able to explain **why the agent responded the way it did**.

---

# 12. Observability

Persist information useful for analyzing the agent.

Examples:

```text
Call start/end

Transcripts

Conversation turns

Detected intent

Extracted entities

Tool calls

Tool arguments

Tool results

Knowledge retrieved

Retrieval scores

Errors

Escalations

Latency

Provider used

Model used

Conversation outcome
```

For voice latency, ideally measure:

```text
STT finalization

retrieval

tool execution

LLM time-to-first-token

TTS time-to-first-audio

end-to-end response latency
```

Provider/model/latency capture must be provider-agnostic so local vs cloud pipelines can later be compared on measured values only (never invented benchmarks). Dimensions for that future evaluation: STT latency, transcription quality, LLM TTFT, tool-calling reliability, TTS first-audio, end-to-end latency, voice quality, RAG/tool accuracy, hardware/resource usage, estimated cost, privacy/local-processing trade-offs.

This does not need to be implemented immediately.

The architecture should simply avoid making this impossible later.

---

# 13. Technologies We Intentionally Do NOT Need Initially

Do not introduce complexity merely because the technologies are popular.

Initially avoid:

```text
LangChain

LangGraph

Multi-agent systems

Redis

Kafka

RabbitMQ

Kubernetes

Pinecone

Qdrant

Microservices

Complex cloud infrastructure
```

Any of these can be introduced later if the project develops a real architectural need for them.

The goal is:

> use the simplest architecture that properly demonstrates the engineering concept.

---

# 14. Deployment

Eventually use:

```text
Docker
Docker Compose
```

Likely services:

```text
frontend
backend
voice-agent
postgres (+ pgvector)
livekit (self-hosted, dev)
ollama (local LLM, dev)
```

Development should work locally before focusing on production infrastructure.

---

# 15. Telephone Integration

Telephone calls should NOT be the first implementation milestone.

Development sequence:

```text
Browser microphone
        ↓
Voice pipeline works
        ↓
Conversation works
        ↓
Tools work
        ↓
Database works
        ↓
RAG works
        ↓
Safety / escalation works
        ↓
Observability works
        ↓
Add SIP / telephone number
```

Later:

```text
Phone number
     ↓
Telephony provider
     ↓
SIP
     ↓
LiveKit
     ↓
Same AI agent
```

Possible telephony providers can be evaluated when this stage is reached.

---

# 16. Initial MVP Scope

Do NOT attempt to build the complete system immediately.

The first realistic product can simulate one automotive workshop.

Example data:

```text
1 workshop

15–20 services

several employees

10–20 customers

10–20 vehicles

several appointments

several active repair orders

a small technical knowledge base

a small business knowledge base
```

This allows us to build realistic scenarios without creating unnecessary data complexity.

---

# 17. Example End-to-End Flow

Customer:

> "Olá, tenho um Peugeot 208 de 2019 que começou a fazer um barulho metálico quando travo."

Flow:

```text
Customer speaks
      ↓
LiveKit runtime receives audio
      ↓
STTProvider (e.g. faster-whisper locally, Deepgram in cloud)
      ↓
Transcript
      ↓
Agent receives message
      ↓
Agent understands:
vehicle = Peugeot 208
year = 2019
symptom = metallic braking noise
      ↓
Agent asks follow-up question
      ↓
Customer answers
      ↓
Agent calls:

search_technical_knowledge(
    query="metallic noise while braking",
    manufacturer="Peugeot",
    model="208",
    year=2019,
    component="brakes"
)

      ↓
RAG returns relevant information
      ↓
Agent explains uncertainty
      ↓
Agent suggests inspection
      ↓
Customer agrees
      ↓
Agent calls:

get_available_appointments(...)

      ↓
Customer chooses time
      ↓
Agent calls:

create_appointment(...)

      ↓
Appointment saved to PostgreSQL
      ↓
Agent confirms appointment verbally
```

The entire sequence should later be observable from the dashboard.

---

# 18. Engineering Principles

Throughout development:

1. Prefer explicit architecture over unnecessary abstraction.

2. Do not allow the LLM to replace deterministic application logic.

3. Database data should be authoritative for workshop state.

4. Never fabricate customer, repair, appointment, pricing, or vehicle information.

5. Retrieval should be observable.

6. Tool calls should be structured and validated.

7. AI uncertainty should be visible to the user when appropriate.

8. Safety-sensitive automotive advice should use explicit policies.

9. Human escalation should always remain possible.

10. Keep components modular enough that providers can be swapped.

11. IMPORTANT: local/free providers implement the architecture; the architecture must NOT be distorted by their limitations. Design contracts for capable cloud providers first, then emulate missing capabilities inside free adapters (e.g. emulate streaming partials, serialize parallel tool calls internally, truncate for small context windows inside the adapter — never by weakening the domain).

12. Keep provider SDKs isolated in infrastructure modules, keep domain/application provider-independent, keep LiveKit isolated to the realtime integration boundary, prefer DI/configuration over hard-coded providers, keep Protocols small, do not over-engineer.

For example:

```text
FasterWhisperSTT
```

could later be replaced with DeepgramSTT without redesigning the application.

Likewise:

```text
OllamaLLM
```

should not become unnecessarily coupled to the domain layer, and must remain swappable with OpenAILLM.

---

# 19. Development Philosophy

We will build this incrementally.

Do not generate the entire application at once.

Each development phase should:

1. Introduce one important concept.
2. Remain understandable.
3. Leave the application working.
4. Be tested before progressing.
5. Avoid premature abstraction.

The approximate progression will be:

```text
Phase 1
Project foundation (monorepo, Docker Compose: LiveKit self-hosted + Postgres/pgvector)

Phase 2
Provider contracts (STT/LLM/TTS/Embedding Protocols, app-owned)

Phase 3
Minimal LiveKit runtime + voice conversation skeleton

Phase 4
One working STT provider (faster-whisper)

Phase 5
One working LLM provider (Ollama / Qwen with tool calling)

Phase 6
One working TTS provider (Piper; Edge-TTS optional dev only)

Phase 7
Basic voice conversation end-to-end (local pipeline)

Phase 8
FastAPI + PostgreSQL

Phase 9
Agent tools + conversation state

Phase 10
Workshop workflows (appointments, repairs, service requests)

Phase 11
Business knowledge RAG (E5 + pgvector + hybrid)

Phase 12
Technical automotive RAG

Phase 13
Guardrails + safety policies + human handoff

Phase 14
Observability + evaluation

Phase 15
Admin dashboard

Phase 16
Cloud provider adapters (Deepgram, OpenAI, ElevenLabs/Cartesia)

Phase 17
Local vs cloud evaluation (measured values only)

Phase 18
Telephone/SIP integration

Phase 19
Optimization and provider comparison
```

Architecture first supports provider substitution; implementation happens incrementally. Do NOT implement all providers at once.

These phases are conceptual and may be adjusted if implementation reveals a better sequence.

---

# 20. Current Technology Decisions

Unless a later requirement gives us a good reason to change them, assume:

```text
VOICE RUNTIME
LiveKit Agents (self-hosted locally for dev) + Python bridge
LiveKit = realtime runtime (transport, audio tracks, session lifecycle,
turns, barge-in, VAD runtime, future SIP) behind voice/livekit/

AGENT LANGUAGE
Python

PROVIDER CONTRACTS
App-owned Protocols: STTProvider, LLMProvider, TTSProvider, EmbeddingProvider
SDK types isolated in infrastructure/providers/

LOCAL BASELINE (default dev, zero/low-cost, for learning/experimentation):
STT: faster-whisper
LLM: Ollama / Qwen (tool-calling capable)
TTS: Piper (preferred); Edge-TTS optional dev only, never a dependency
EMBEDDINGS: sentence-transformers multilingual-e5-small (PT+EN) + pgvector

CLOUD TARGETS (first-class future adapters, not built now):
STT: Deepgram
LLM: OpenAI
TTS: ElevenLabs and/or Cartesia
EMBEDDINGS: optionally OpenAI embeddings (E5 remains valid)

Selection via config, e.g.:
STT_PROVIDER=faster_whisper | deepgram
LLM_PROVIDER=ollama | openai
TTS_PROVIDER=piper | edge_tts | elevenlabs | cartesia
EMBEDDING_PROVIDER=e5 | openai

BACKEND
FastAPI

SCHEMA VALIDATION
Pydantic

ORM
SQLAlchemy

DATABASE MIGRATIONS
Alembic

DATABASE
PostgreSQL

VECTOR SEARCH
pgvector

RAG
Custom Python retrieval implementation (no LangChain unless justified)

FRONTEND
Next.js
TypeScript
Tailwind CSS

REALTIME BROWSER TRANSPORT
LiveKit / WebRTC

TELEPHONY LATER
SIP + LiveKit
with an external telephony provider

CONTAINERS
Docker
Docker Compose
```

Do not describe self-hosted infrastructure as permanently free in production; local is for development/validation.

---

# Final Goal

The final project should demonstrate that I understand how to engineer a production-oriented AI application rather than simply call an LLM API.

The finished system should demonstrate:

```text
Realtime AI
+
Voice
+
Agent orchestration
+
Tool calling
+
Structured workflows
+
RAG
+
Databases
+
Guardrails
+
Human escalation
+
Observability
+
Full-stack engineering
+
Provider-agnostic architecture (local ↔ cloud interchangeable)
```

A final engineering evaluation should compare, on measured values only:

```text
LOCAL: faster-whisper → Qwen via Ollama → Piper
  vs
CLOUD: Deepgram → OpenAI → ElevenLabs / Cartesia
```

Long-term positioning (future goals, not yet implemented):

* "Built a provider-agnostic real-time AI voice agent using LiveKit Agents, supporting interchangeable cloud and local STT, LLM and TTS providers, with tool calling, RAG, PostgreSQL/pgvector and real-time observability."
* "Integrated Deepgram, OpenAI and ElevenLabs/Cartesia for the cloud pipeline and evaluated it against a fully local pipeline using Whisper, Ollama and Piper."

Do not present these as done until the integrations and measurements exist. The abstraction exists to improve engineering quality, learning and experimentation — it is not the product itself. The product remains the AI Automotive Service Advisor described above.

The priority is not the number of features.

The priority is to build a technically well-designed, understandable, observable system where AI is integrated into real software engineering workflows.

When helping implement this project, always consider this document as the architectural and product context.

Do not build several phases ahead unless explicitly asked.

For each implementation request:

* First inspect the existing repository.
* Respect the current architecture.
* Explain significant architectural decisions.
* Avoid introducing unnecessary dependencies.
* Keep changes focused on the requested phase.
* Update relevant documentation when architecture changes.
* Prefer maintainable production-style code over quick demos.
