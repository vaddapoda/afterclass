# Afterclass

**Afterclass** is a voice-first AI learning companion designed to help students turn lectures and study materials into an interactive knowledge base—supporting lecture recording/upload, transcripts, structured notes, voice Q&A, quizzes, and flashcards.

> **Current status:** Phases 1–3 are implemented in the current working tree. Afterclass supports local lecture-audio ingestion and transcription, timestamp-preserving transcript chunking, Ollama-backed structured lecture analysis, validated transcript citations, immutable analysis history, and an integrated learning workspace. Document retrieval, grounded Q&A, voice interaction, and revision tools remain future phases. See [docs/architecture.md](docs/architecture.md) for the architecture and roadmap.

## Tech Stack

- **Frontend:** Next.js (App Router), React, TypeScript, Tailwind CSS
- **Backend:** Python 3.12, FastAPI, Pydantic v2, Uvicorn
- **Storage & Metadata:** Local filesystem + async SQLite (`aiosqlite`) behind a `LectureRepository` protocol
- **Speech Transcription:** Local MLX Whisper (`mlx-whisper` optional extra, Apple Silicon)
- **Lecture Intelligence:** Provider-independent LLM interface with an Ollama adapter; versioned prompts and Pydantic-validated, transcript-grounded analysis
- **Planned AI / Data:** Document ingestion, embeddings, retrieval, voice interaction, quizzes, flashcards, and production deployment

## Project Structure

```text
Afterclass/
├── backend/              # Python 3.12 FastAPI modular monolith
│   ├── app/
│   │   ├── api/          # Versioned API router and route handlers (health, lectures)
│   │   ├── core/         # Config (pydantic-settings), logging, error handling
│   │   ├── models/       # Domain entities (lectures, transcript segments, analysis runs)
│   │   ├── processors/   # Audio validation, filename sanitization, ffprobe probing
│   │   ├── repositories/ # LectureRepository protocol + SQLite implementation
│   │   ├── schemas/      # Pydantic request/response DTOs
│   │   ├── services/     # Storage, lecture jobs, STT and LLM providers, intelligence
│   │   └── main.py       # FastAPI application factory & lifespan hooks
│   ├── tests/            # Pytest suite (mocked STT, isolated temp storage)
│   └── pyproject.toml    # Dependencies, optional [mlx] extra, pytest, and ruff config
├── frontend/             # Next.js + TypeScript + Tailwind CSS app
│   └── src/
│       ├── app/          # App Router pages, layout, global styles
│       ├── components/   # Upload, library/workspace, transcript and analysis views
│       └── lib/          # Public config, typed API client (with upload progress), formatters
├── docs/
│   └── architecture.md   # Architecture, data flows, and roadmap
├── infrastructure/       # Planned Docker / Compose definitions
├── storage/              # Local audio uploads & SQLite DB (git-ignored contents)
└── .env.example          # Environment variable template
```

## Prerequisites

- **Python 3.12+** (a `.venv` is expected at the repo root)
- **Node.js 20+** and **npm**
- **`ffmpeg` and `ffprobe`** (e.g. `brew install ffmpeg`) — required by MLX Whisper to decode audio and by Afterclass to detect duration
- **Apple Silicon Mac** for local MLX Whisper inference

## Configuration

Copy the root environment template (never commit `.env` or `.env.local`):

```bash
cp .env.example .env
```

The backend loads variables from the process environment first, then falls back to the repository root `.env` file.

### Whisper model downloads & sizes

Automatic model downloads are **disabled by default** (`WHISPER_ALLOW_MODEL_DOWNLOAD=false`) so Afterclass never downloads multi-GB weights unexpectedly. Before running real transcription:

1. Choose a model in `.env` (`WHISPER_MODEL`):
   - `mlx-community/whisper-tiny` (~75 MB) — fastest, good for smoke testing
   - `mlx-community/whisper-base` (~145 MB)
   - `mlx-community/whisper-small` (~460 MB)
   - `mlx-community/whisper-medium` (~1.5 GB)
   - `mlx-community/whisper-large-v3-turbo` (~1.6 GB) — default, strong accuracy on Apple Silicon
2. Either set `WHISPER_ALLOW_MODEL_DOWNLOAD=true` to download the weights once into `~/.cache/huggingface/hub` on first transcription, or point `WHISPER_MODEL` to a local model directory.
3. Optional transcription tuning in `.env`:
   - `WHISPER_LANGUAGE=en` — forces English decoding (skips auto-detection on the first 30 seconds). Leave commented to auto-detect.
   - `WHISPER_INITIAL_PROMPT=` — empty by default; forwarded to MLX Whisper only when non-empty. Later, this can be populated with course-specific vocabulary, proper nouns, or acronyms (for example, key terms from a syllabus or lecture title) to improve recognition accuracy.

For the frontend, if you want to customize the backend API URL, create `frontend/.env.local`:

```bash
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

## Backend Setup & Development

1. **Create and activate a Python 3.12 virtual environment** (skip creation if `.venv` already exists):

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install backend and dev dependencies** (add `mlx` on Apple Silicon for real local transcription):

   ```bash
   pip install -e "./backend[dev,mlx]"
   ```

   For lightweight environments or CI without MLX Whisper:

   ```bash
   pip install -e "./backend[dev]"
   ```

3. **Run the API server independently:**

   ```bash
   cd backend
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

   Endpoints:
   - Liveness probe: `GET http://127.0.0.1:8000/health`
   - API health check: `GET http://127.0.0.1:8000/api/v1/health`
   - Upload lecture audio: `POST /api/v1/lectures` (optional `?auto_transcribe=true`)
   - List lectures: `GET /api/v1/lectures`
   - Get lecture metadata/status: `GET /api/v1/lectures/{lecture_id}`
   - Start or retry transcription: `POST /api/v1/lectures/{lecture_id}/transcribe`
   - Get timestamped transcript: `GET /api/v1/lectures/{lecture_id}/transcript`
   - Generate a new analysis run: `POST /api/v1/lectures/{lecture_id}/analysis`
   - Get latest analysis: `GET /api/v1/lectures/{lecture_id}/analysis`
   - List analysis history: `GET /api/v1/lectures/{lecture_id}/analyses`
   - Get a specific analysis run: `GET /api/v1/lectures/{lecture_id}/analyses/{analysis_id}`
   - Delete lecture & local file: `DELETE /api/v1/lectures/{lecture_id}`
   - Interactive OpenAPI docs (non-production): `http://127.0.0.1:8000/docs`

4. **Run tests and linting** (tests mock the STT provider and use isolated temp directories):

   ```bash
   pytest backend
   ruff check --config backend/pyproject.toml backend
   ruff format --config backend/pyproject.toml --check backend
   ```

## Frontend Setup & Development

1. **Install dependencies:**

   ```bash
   cd frontend
   npm install
   ```

2. **Run the dev server independently:**

   ```bash
   cd frontend
   npm run dev
   ```

   Open http://localhost:3000. The workspace uses the versioned API for lecture uploads, transcription status, transcripts, and analysis history.

3. **Type-check, lint, and build:**

   ```bash
   cd frontend
   npm run lint
   npm run build
   ```

## Engineering Principles

- Modular monolith first — clear internal boundaries without premature microservices.
- Async-ready FastAPI endpoints and service boundaries.
- Environment-driven configuration; secrets never committed to git.
- Structured logging with `X-Request-ID` correlation across requests and errors.
- Minimal dependencies per phase — no heavy ML packages installed until needed.
