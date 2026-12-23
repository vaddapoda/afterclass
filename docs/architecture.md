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

The current workspace includes lecture upload, library/status views, timestamped transcript navigation, structured analysis, and source-reference navigation. Later phases extend this workspace with document retrieval, Q&A, voice, and revision features.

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
| `models/` | Domain entities for lectures, transcript segments, and immutable analysis runs. |
| `services/` | Business orchestration for lectures, transcription, storage, LLM providers, and source-grounded intelligence. |
| `processors/` | Audio validation and media metadata probing. Transcript chunking currently lives under `services/intelligence/`. |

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

## 8. Implemented Foundations: Audio Ingestion & Local Transcription

- **Metadata persistence:** `app/repositories/base.py` defines the async `LectureRepository` `Protocol`. Phase 2 uses `SQLiteLectureRepository` (`aiosqlite` with WAL mode, `PRAGMA foreign_keys = ON`, and `ON DELETE CASCADE` on `transcript_segments`). Migrating to PostgreSQL later requires adding a `PostgresLectureRepository` without changing routes or services.
- **Safe streaming uploads:** `AudioStorageService` streams multipart uploads to disk in configurable chunks (`UPLOAD_CHUNK_SIZE_BYTES`, default 1 MB), enforces `MAX_UPLOAD_SIZE_BYTES` mid-stream, cleans up partial files on any failure, stores files exclusively as `<lecture_id>.<ext>`, and guards all path operations against traversal.
- **Provider-independent STT:** `TranscriptionProvider` (`app/services/transcription/base.py`) defines a minimal sync contract offloaded via `asyncio.to_thread`. `MLXWhisperProvider` caches the loaded model inside MLX's `ModelHolder` across requests, serializes GPU inference with a lock, resolves Homebrew `ffmpeg` when missing from `PATH`, refuses automatic model downloads unless `WHISPER_ALLOW_MODEL_DOWNLOAD=true`, and never falls back to a cloud API.
- **Language & initial prompt:** `WHISPER_LANGUAGE` (set to `en` in local `.env`, configurable via env) avoids auto-detection overhead/misdetection. Optional `WHISPER_INITIAL_PROMPT` is empty by default and forwarded only when configured so future course metadata can supply domain-specific vocabulary, proper nouns, and acronyms without hardcoding terminology.
- **Performance instrumentation:** `MLXWhisperProvider` measures `model_load_seconds`, `model_cache_hit`, and GPU-synchronized `inference_seconds` (`mx.synchronize()`) using `time.perf_counter()`. `TranscriptionJobRunner` additionally tracks `total_job_seconds` and computes Real-Time Factor (`inference_seconds / audio_duration_seconds`, safely returning `None` for missing/zero duration), emitting structured logs (`lecture_id`, `model`, `audio_duration_seconds`, `inference_seconds`, `model_load_seconds`, `model_cache_hit`, `total_job_seconds`, `rtf`) without exposing local paths or internal metrics via HTTP responses.
- **Background jobs:** `TranscriptionJobRunner` processes jobs sequentially via a single-worker `asyncio.Queue` started in FastAPI's `lifespan` (preventing concurrent Metal GPU contention on unified memory). Job statuses (`uploaded` → `queued` → `processing` → `completed` / `failed`) persist in SQLite, and any jobs left in `queued`/`processing` across a restart are automatically marked `failed` on startup so users can retry them.
- **Diarisation & diagnostics readiness:** `TranscriptSegment` includes a nullable `speaker` field, a stable zero-based `segment_index`, and nullable raw decoder diagnostics (`avg_logprob`, `no_speech_prob`, `compression_ratio`) persisted in SQLite via an additive schema migration. These raw values are intentionally kept internal for future confidence analysis so the existing transcript API and frontend remain unchanged.

## 9. Evolution Roadmap

The roadmap below reflects the current product direction. The implemented application remains a local-first modular monolith; PostgreSQL, Qdrant, Redis, Celery, and cloud deployment are not prerequisites for the next learning features.

1. **Phase 1 — Foundation (complete):** FastAPI and Next.js application structure, configuration, logging, request IDs, error handling, documentation, and automated tests.
2. **Phase 2 — Lecture Audio Ingestion & Local Transcription (complete):** Validated audio uploads, local storage, SQLite persistence, background transcription with MLX Whisper, job recovery, timestamped transcript segments, and the upload/transcript UI.
3. **Phase 3 — Lecture Intelligence & Learning Workspace (implemented in the current working tree):** Provider-independent LLM interface with Ollama, timestamp-preserving transcript chunking, structured source-grounded analysis, definitions/concepts/relationships/formulas, exam-relevance classification, immutable analysis history, and the integrated library/transcript/analysis workspace. The analysis service currently sends all transcript chunks in one LLM request; context budgeting or hierarchical synthesis is still needed for very long lectures.
4. **Phase 4 — Knowledge Base & Document Intelligence:** PDF ingestion, document parsing, chunking, embeddings, retrieval across lectures and documents, and source-grounded citations. Integrate these capabilities into the existing workspace rather than rebuilding the frontend.
5. **Phase 5 — AI Learning Companion:** Grounded text Q&A over the student's lectures and documents, follow-up questions, conversation history, and citation navigation.
6. **Phase 6 — Voice Interaction:** Voice input/output, streaming responses, interruption handling, and latency/reliability improvements.
7. **Phase 7 — Active Revision:** Quiz and flashcard generation, answer evaluation, spaced revision, and progress tracking.
8. **Phase 8 — Production Readiness:** Authentication/accounts, authorization, security hardening, backups, deployment, performance, observability, and reliability. Introduce external infrastructure only where measured needs justify it.

### Current Phase 3 boundaries

- Analysis runs are immutable and retain prompt/schema versions, provider/model metadata, a transcript SHA-256 fingerprint, and source segment count.
- The backend validates model-provided segment IDs against the lecture transcript and derives citation timestamps from the stored segments. Model-generated timestamps are not trusted.
- Historical analysis payloads remain readable when newer knowledge fields are absent; those fields default to empty collections.
- Analysis output is grounded in the transcript, not an external textbook or syllabus. Exam-relevance categories distinguish direct lecturer hints from analytical emphasis and model inference.
- The current implementation does not yet provide PDF ingestion, embeddings, cross-lecture retrieval, conversational Q&A, or voice interaction.
