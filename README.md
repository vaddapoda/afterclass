# Afterclass

**Afterclass** is a voice-first AI learning companion designed to help students turn lectures and study materials into an interactive knowledge base—supporting lecture recording/upload, transcripts, structured notes, voice Q&A, quizzes, and flashcards.

> **Current status:** Phase 1 — **Foundation**. This repository currently provides a clean, tested modular-monolith baseline for the FastAPI backend and Next.js frontend. Feature work (transcription, RAG, voice Q&A, quizzes, flashcards) is intentionally deferred to later phases. See [docs/architecture.md](docs/architecture.md) for the full design and roadmap.

## Tech Stack

- **Frontend:** Next.js (App Router), React, TypeScript, Tailwind CSS
- **Backend:** Python 3.12, FastAPI, Pydantic v2, Uvicorn
- **Planned AI / Data:** MLX Whisper / Whisper, Sentence Transformers, provider-independent LLM layer, Qdrant, PostgreSQL, Docker (and Redis + Celery later)

## Project Structure

```text
Afterclass/
├── backend/              # Python 3.12 FastAPI modular monolith
│   ├── app/
│   │   ├── api/          # Versioned API router and route handlers
│   │   ├── core/         # Config (pydantic-settings), logging, error handling
│   │   ├── models/       # Future domain & persistence models
│   │   ├── processors/   # Future ingestion & transcription processors
│   │   ├── schemas/      # Pydantic request/response DTOs
│   │   ├── services/     # Future business logic & provider interfaces
│   │   └── main.py       # FastAPI application factory & entrypoint
│   ├── tests/            # Pytest suite
│   └── pyproject.toml    # Dependencies, pytest, and ruff configuration
├── frontend/             # Next.js + TypeScript + Tailwind CSS app
│   └── src/
│       ├── app/          # App Router pages, layout, global styles
│       ├── components/   # Reusable UI components
│       └── lib/          # Public config & typed API client helpers
├── docs/
│   └── architecture.md   # Architecture, data flows, and roadmap
├── infrastructure/       # Planned Docker / Compose definitions
├── storage/              # Local dev storage (git-ignored contents)
└── .env.example          # Environment variable template
```

## Prerequisites

- **Python 3.12+** (a `.venv` is expected at the repo root)
- **Node.js 20+** and **npm**

## Configuration

Copy the root environment template (never commit `.env` or `.env.local`):

```bash
cp .env.example .env
```

The backend loads variables from the process environment first, then falls back to the repository root `.env` file.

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

2. **Install backend and dev dependencies:**

   ```bash
   pip install -e "./backend[dev]"
   ```

3. **Run the API server independently:**

   ```bash
   cd backend
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

   Endpoints:
   - Liveness probe: http://127.0.0.1:8000/health
   - API health check: http://127.0.0.1:8000/api/v1/health
   - Interactive OpenAPI docs (non-production): http://127.0.0.1:8000/docs

4. **Run tests and linting:**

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

   Open http://localhost:3000. The foundation page checks `GET /api/v1/health` and degrades gracefully when the backend is not running.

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
