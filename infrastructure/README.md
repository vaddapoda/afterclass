# Infrastructure

This directory will hold containerization and local orchestration definitions for Afterclass as backing services are introduced.

## Planned Services

| Service | Purpose | Phase |
| --- | --- | --- |
| **PostgreSQL** | Primary relational store (courses, lectures, transcripts, notes, quizzes, flashcards, job status) | Phase 2 |
| **Qdrant** | Vector database for semantic search and RAG retrieval over lecture chunks | Phase 2 |
| **Redis** | Message broker and result backend for asynchronous job queues | Later (with Celery) |

## Planned Files

- `docker-compose.yml` — local development services (PostgreSQL, Qdrant, optional Redis profile)
- `backend.Dockerfile` — production container image for the FastAPI API (and future worker entrypoint)
- `frontend.Dockerfile` — production container image for the Next.js web app

> **Note:** Docker files are intentionally deferred until PostgreSQL and Qdrant are wired into the backend so every service definition can be verified end-to-end when introduced.
