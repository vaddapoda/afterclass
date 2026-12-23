# Afterclass Architecture

## 1. Architectural Style: Modular Monolith

Afterclass starts as a **modular monolith** consisting of:

1. **Web Frontend (`frontend/`)** — Next.js (App Router), React, TypeScript, and Tailwind CSS.
2. **Backend API (`backend/`)** — Python 3.12, FastAPI, and Pydantic v2.
3. **Backing Services (planned in later phases)** — PostgreSQL, Qdrant, object/local file storage, and local or cloud AI model providers.

### Why a modular monolith first?

- **Velocity with clear boundaries:** Domain modules live in one deployable backend with strict internal interfaces, avoiding distributed tracing, network serialization, and deployment overhead before the domain stabilizes.
- **Easy extraction later:** Long-running compute tasks (audio transcription, embedding generation, note/quiz generation) sit behind service and processor interfaces. When workload demands it, those same processors can run inside Celery workers backed by Redis without rewriting business logic.
- **Independent frontend and backend:** The Next.js app communicates with FastAPI exclusively over versioned HTTP APIs (`/api/v1/*`) and, later, streaming/WebSocket endpoints for voice interaction.

---

## 2. High-Level Component Diagram

```mermaid
flowchart LR
    Student["Student Browser\n(Next.js + React + Tailwind)"]
    API["FastAPI Backend\n(/api/v1/*)"]
    Services["Domain Services\n(lectures, notes, rag, voice, quizzes)"]
    Processors["Ingestion Processors\n(audio, chunking, indexing)"]
    Providers["Provider Adapters\n(STT, Embeddings, LLM, Storage)"]
    PG[("PostgreSQL\n(planned)")]
    QD[("Qdrant\n(planned)")]
    FS[("Local / Object Storage\n(storage/)")]
    Models["Local or Cloud AI\n(MLX Whisper, Ollama, Cloud APIs)"]

    Student -- "HTTPS JSON / Streaming" --> API
    API --> Services
    Services --> Processors
    Services --> Providers
    Services --> PG
    Services --> QD
    Providers --> FS
    Providers --> Models
```

---

## 3. Repository & Layer Responsibilities

### Frontend (`frontend/src/`)

| Path | Responsibility |
| --- | --- |
| `app/` | Next.js App Router pages, layouts, and global styling. |
| `components/` | Reusable UI components (kept focused and decoupled from transport logic). |
| `lib/config.ts` | Public environment configuration (`NEXT_PUBLIC_API_URL`). |
| `lib/api.ts` | Typed HTTP client helpers for calling the FastAPI backend. |

In later phases, browser-side audio recording, transcript viewing, citation display, and interactive flashcard/quiz views will build on this shell.

### Backend (`backend/app/`)

| Path | Responsibility |
| --- | --- |
| `main.py` | Application factory (`create_app`), lifespan hooks, CORS, request ID middleware, and router registration. |
| `core/config.py` | Typed `pydantic-settings` configuration loaded from environment variables and root `.env`. |
| `core/logging.py` | Structured logging (`console` or `json`) with per-request correlation IDs (`X-Request-ID`). |
| `core/errors.py` | `AppError` base exception, standard JSON error envelope, and FastAPI exception handlers. |
| `api/router.py` | Aggregates versioned route modules under `API_V1_PREFIX` (default `/api/v1`). |
| `api/routes/` | Thin HTTP handlers responsible for validation, auth/deps, and delegating to services. |
| `schemas/` | Pydantic request/response DTOs representing the external HTTP contract. |
| `models/` | *Planned:* Persistence models (SQLAlchemy ORM) and core domain entities. Kept separate from HTTP schemas. |
| `services/` | *Planned:* Business logic orchestration and abstract provider interfaces (LLM, STT, embeddings, storage). |
| `processors/` | *Planned:* Stateless media/text pipeline stages (audio preprocessing, transcription, chunking, embedding prep). |

> **Dependency direction:** `api/routes` → `services` → `processors` / `models` / provider adapters. Core utilities (`core/`) may be imported by any layer.

---

## 4. Communication Patterns

### Frontend ↔ Backend

- **REST over JSON (`/api/v1/*`):** Standard CRUD, status queries, note/quiz retrieval, and health checks.
- **CORS:** Explicitly allow-listed via `CORS_ORIGINS` (comma-separated string or JSON list).
- **Request Correlation:** Every request accepts or generates an `X-Request-ID` header, echoes it on both success and error responses, and attaches it to all structured logs.
- **Consistent Errors:** All error responses follow a predictable envelope:

  ```json
  {
    "error": {
      "code": "not_found",
      "message": "Not Found",
      "request_id": "abc123...",
      "details": {}
    }
  }
  ```

- **Future Streaming / Voice:** Server-Sent Events (SSE) for streaming LLM answers and WebSockets (or chunked HTTP uploads) for low-latency voice interaction.

### Health & Readiness

- `GET /health` — Lightweight process liveness probe (no external dependencies). Intended for container orchestrators and uptime checks.
- `GET /api/v1/health` — Versioned diagnostic endpoint returning service metadata and a `checks` map ready to report PostgreSQL, Qdrant, and provider readiness once integrated.

---

## 5. Planned Provider-Independent Architecture

To avoid vendor lock-in and support both privacy-first local workflows (especially Apple Silicon) and cloud APIs, external AI capabilities will be wrapped behind Python `Protocol` interfaces inside `app/services/`:

| Capability | Interface (planned) | Preferred Local Option | Cloud / Alternative Options |
| --- | --- | --- | --- |
| **Speech-to-Text** | `TranscriptionProvider` | MLX Whisper (Apple Silicon) | `faster-whisper`, OpenAI Whisper API |
| **LLM** | `LLMProvider` | Ollama / OpenAI-compatible local server | OpenAI, Anthropic, Gemini |
| **Embeddings** | `EmbeddingProvider` | Sentence Transformers | Provider embedding APIs |
| **File Storage** | `StorageProvider` | Local filesystem (`storage/`) | S3-compatible object storage |

Providers will be selected purely through environment configuration and constructed via lightweight factories/FastAPI dependencies so tests can substitute deterministic fakes.

---

## 6. Planned Core Data Flows

### Lecture Ingestion (Phase 2–3)

1. Client uploads or records audio → backend validates and stores raw file via `StorageProvider`.
2. Backend creates a `lecture` record and ingestion `job` record in PostgreSQL.
3. Ingestion processor runs asynchronously (FastAPI background task initially; Celery + Redis later):
   - Normalizes audio if needed (`ffmpeg`).
   - Transcribes audio with timestamps via `TranscriptionProvider`.
   - Stores transcript segments in PostgreSQL.
   - Chunks transcript semantically and embeds chunks via `EmbeddingProvider`.
   - Upserts vectors + metadata (`course_id`, `lecture_id`, timestamps) into Qdrant.
4. Job status transitions cleanly (`pending` → `processing` → `completed` / `failed`).

### Voice Q&A / RAG (Phase 4)

1. Student asks a question via voice (or text).
2. Audio question is transcribed to text via `TranscriptionProvider`.
3. Query is embedded and matched against Qdrant (filtered by course/lecture scope).
4. Relevant timestamped transcript chunks are assembled into a grounded prompt.
5. `LLMProvider` streams an answer with source citations back to the client.

### Study Artifacts (Phase 5)

- Structured lecture notes, summaries, key concepts, quizzes, and flashcards are generated asynchronously from stored transcripts via `LLMProvider`, validated against strict Pydantic output schemas, and persisted in PostgreSQL.

---

## 7. Security, Configuration & Observability

- **Secrets:** Never committed. Loaded from environment variables (or git-ignored `.env`).
- **API Docs:** `/docs` and `/redoc` are automatically disabled when `APP_ENV=production`.
- **Error Safety:** Unexpected exceptions log full tracebacks server-side with `request_id` while returning a generic `internal_server_error` message to clients.
- **Logging:** Controlled by `LOG_LEVEL` and `LOG_FORMAT` (`console` for local dev, `json` for production log aggregation).
- **Testing:** `create_app(settings=...)` allows isolated pytest suites with zero dependency on local `.env` files or running external services.

---

## 8. Evolution Roadmap

1. **Phase 1 — Foundation (current):** Repo structure, FastAPI backend skeleton, health endpoints, config/logging/error handling, Next.js + TypeScript + Tailwind frontend shell, architecture docs, automated tests.
2. **Phase 2 — Data & Docker:** Docker Compose for PostgreSQL + Qdrant, SQLAlchemy async models, Alembic migrations, repository layer, readiness checks in `/api/v1/health`.
3. **Phase 3 — Ingestion & Transcription:** Course/lecture CRUD, file upload pipeline, `TranscriptionProvider` (MLX Whisper default on Apple Silicon), structured transcript viewer.
4. **Phase 4 — Embeddings, RAG & Voice Q&A:** Chunking, Sentence Transformers embeddings, Qdrant indexing, `LLMProvider` abstraction, grounded chat & voice Q&A with timestamp citations.
5. **Phase 5 — Study Artifacts & Scaling:** Notes, quizzes, flashcards with structured Pydantic outputs; introduce Redis + Celery workers for resilient background processing.
