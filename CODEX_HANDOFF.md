# Afterclass — Codex Project Handoff

## Product vision

**Product:** Afterclass
**Tagline:** “Your learning doesn't end when class does.”

Afterclass is a voice-first AI learning companion. Students should be able to record or upload lectures, transcribe them with timestamps, generate reliable study material, ingest PDFs, search across their material with citations, and ask questions conversationally by voice.

Core loop:
1. Record or upload a lecture.
2. Transcribe it with timestamps (speaker diarisation later).
3. Generate structured, source-grounded notes and summaries.
4. Ingest PDFs and course material.
5. Search and retrieve information with citations to transcript timestamps or document pages.
6. Ask questions about the material in a voice-first conversational interface.
7. Generate quizzes, flashcards, and revision material.

**Priority:** reliable record → understand → retrieve → answer by voice. Do not prioritise secondary features before this works well.

## Product and design principles

Afterclass must not look like generic AI SaaS.

Avoid:
- Purple/blue gradients, glowing blobs, floating orbs, particle effects.
- Excessive rounded cards, nested containers, generic dashboard layouts.
- Robot/sparkle motifs and AI-themed decorative icons.
- Visual clutter and unnecessary animations.

Prefer:
- Distinctive editorial/productivity/digital-reading aesthetic.
- Strong intentional typography, spacing, and visual hierarchy.
- Restrained but memorable palette.
- Purposeful asymmetry, clean layouts, subtle separators, deliberate geometry.
- Beautiful transcript and document reading experiences.
- A cohesive design system across screens.

Every screen should look intentionally designed, not templated.

## Development workflow and user preferences

- Avoid unnecessary clarification questions. Make reasonable assumptions and proceed; ask only when essential.
- Batch related implementation work instead of asking for tiny file-by-file terminal operations.
- Give exact, copy-pasteable commands and specify the working directory.
- Be accurate. Do not claim something is implemented or tested unless verified.
- Do not make blind edits to files that have not been inspected.
- Keep the user involved in reviewing code and understanding major decisions.
- Do not suggest Antigravity: the user said their remaining weekly quota is too low.
- Prefer a modular monolith initially. Avoid premature microservices or infrastructure.
- Do not add dependencies or frameworks without a clear reason.
- Include tests, linting, formatting, and Git checkpoints in each milestone.

## Environment and repository

- Machine: MacBook Air M5, 16GB unified memory, Apple Silicon, macOS.
- Project root: `~/Developer/Afterclass`
- Backend: `~/Developer/Afterclass/backend`
- Python: 3.12.16
- Virtual environment: `~/Developer/Afterclass/.venv`
- Activate from project root: `source .venv/bin/activate`
- Activate from backend: `source ../.venv/bin/activate`
- GitHub repository: https://github.com/vaddapoda/afterclass.git
- Main branch: `main`
- GitHub CLI installed and configured for HTTPS Git authentication.
- Homebrew binaries may need `/opt/homebrew/bin` in PATH.
- ffmpeg and ffprobe: `/opt/homebrew/bin/ffmpeg`, `/opt/homebrew/bin/ffprobe`.

Inspect `git status` and current branch before editing or committing. Do not overwrite existing user changes.

## Technology stack

### Frontend
- Next.js 16
- React 19
- TypeScript
- Tailwind CSS 4

### Backend
- Python 3.12
- FastAPI
- Pydantic / pydantic-settings
- SQLite for initial local metadata
- aiosqlite
- httpx

### Speech and AI
- Local speech-to-text: MLX Whisper on Apple Silicon.
- Current Whisper model: `mlx-community/whisper-large-v3-turbo`
- Local LLM runtime: Ollama.
- Provider-independent LLM interface.
- Current configured Ollama model: `mimo-v2.6:latest`
- Other locally available models: `qwen3.5:9b`, `qwen2.5-coder:7b`, `gemma4:12b`.
- Embeddings: Sentence Transformers planned.
- Qdrant may be considered later if justified; do not introduce a vector database prematurely.
- PostgreSQL may replace SQLite when needed.
- Redis/Celery only if actual workload requires them.

Avoid LlamaIndex initially. Build and understand chunking, embeddings, retrieval, and source attribution directly.

## Completed work

### Phase 1 — Application foundation
Completed and committed:
- FastAPI backend foundation.
- Next.js frontend foundation.
- Configuration, structured logging, request ID middleware, error handling.
- Architecture documentation, README, environment template.
- Test and lint tooling.

### Phase 2 — Lecture upload and transcription
Completed and committed:
- Audio upload and validation.
- Streaming file storage and file-size limits.
- SQLite lecture repository.
- Provider-independent transcription interface.
- MLX Whisper implementation.
- Background sequential transcription worker.
- Persistent job states and interrupted-job recovery.
- Lecture list, upload progress, transcript viewer, retry/retranscribe controls.
- API endpoints for upload, list, retrieve, transcribe, transcript, and delete.

A real transcription test succeeded:
- Audio duration: 943.5 seconds (15m 43.5s).
- 247 transcript segments.
- Model load: 0.713s.
- Inference: 26.369s.
- Total job: 27.937s.
- Approximate real-time factor: 0.0279 (~35.8x real time).
- Transcript accuracy was not independently verified; do not treat speed or segment count as proof of accuracy.

### Phase 3.1 — Ollama integration
Completed:
- `backend/app/services/llm/base.py`
- `backend/app/services/llm/ollama_provider.py`
- `backend/app/services/llm/factory.py`
- Settings for LLM provider, Ollama URL, model, and timeout.
- `httpx` moved to main backend dependencies.
- Tests for success, missing system prompt, timeout, connection error, HTTP errors, empty response, and provider factory.
- Manual Ollama request succeeded using Mimo v2.6.

Configuration issue to verify:
- `Settings.DEFAULT_ENV_FILE` resolves to the project root `.env` (`Afterclass/.env`), not `backend/.env`.
- A `.env` was previously created in `backend/`. Verify both paths before moving anything; do not overwrite an existing root `.env`.
- Settings defaults matched the earlier test, so a successful provider test does not prove the backend `.env` was loaded.

### Phase 3.2 — Timestamp-preserving transcript chunking
Implemented and tested:
- `backend/app/services/intelligence/__init__.py`
- `backend/app/services/intelligence/chunking.py`
- `backend/tests/test_transcript_chunking.py`

`TranscriptChunk` stores:
- `chunk_index`
- `start_time`
- `end_time`
- `text`
- `segment_ids`
- `segment_indices`

`chunk_transcript()`:
- Groups consecutive transcript segments.
- Has configurable `max_chars` and `max_duration_seconds`.
- Does not split individual Whisper segments.
- Keeps oversized individual segments intact.
- Preserves source IDs, indices, order, and timestamps.
- Does not overlap chunks.

Latest test output:
- `51 passed`
- `ruff check app tests`: passed
- `ruff format app tests`: passed
- `ruff format --check app tests`: passed
- 44 files formatted.

The user said they completed the Phase 3.2 commit and push. Verify Git state before assuming the exact commit exists.

## Existing domain model

File: `backend/app/models/lecture.py`

`TranscriptSegment` is a slotted dataclass with:
- `id: str`
- `lecture_id: str`
- `segment_index: int`
- `start_time: float`
- `end_time: float`
- `text: str`
- `speaker: str | None = None`
- `avg_logprob: float | None = None`
- `no_speech_prob: float | None = None`
- `compression_ratio: float | None = None`

`Lecture` contains metadata, upload details, duration, status, transcription provider/model/language, and lifecycle timestamps.

Raw Whisper diagnostics are retained for future confidence analysis.

## Next milestone — Phase 3.3: Structured lecture analysis

Build on the existing chunker and `LLMProvider` abstraction.

Expected outputs:
1. Lecture overview and summary.
2. Topics and subtopics.
3. Key explanations.
4. Definitions.
5. Concepts and relationships.
6. Important formulas where present.
7. Exam-relevant points.
8. Source references to original transcript segments and timestamps.

Critical grounding requirements:
- Never modify or replace the original transcript.
- Preserve the distinction between explicit statements, allegations, examples, speculation, and inference.
- Do not turn uncertain claims into established facts.
- Do not invent details, formulas, or timestamps.
- Every generated claim should have traceable source segment IDs and timestamp ranges.
- If the transcript does not support a claim, state that it is not established by the source.
- Validate structured model output before persistence.
- Keep prompts and schemas versionable.
- Design analysis so it can be rerun when model or prompt versions change.
- Start with deterministic, testable backend services; do not build the frontend study workspace before the backend output contract is reliable.

Suggested sequence:
- 3.3: analysis schemas, prompt, provider call, validation, persistence.
- 3.4: definitions, formulas, concepts, relationships, and exam relevance.
- 3.5: frontend study workspace.
- 3.6: source references and validation refinements.

Do not implement all phases in one giant unreviewed change. Work in cohesive milestones and preserve passing tests.

## LLM provider strategy: Ollama and Gemini

- Keep Ollama as the local provider and current default.
- Consider adding Google Gemini as an optional provider through the same `LLMProvider` interface.
- Do not assume Gemini's free tier is unlimited, stable, or appropriate for private lecture content. Verify current quotas, model availability, and data-use terms before recommending it.
- Benchmark Ollama Mimo v2.6 and Gemini on the same lecture transcripts.
- Evaluate factual accuracy, unsupported inference, uncertainty preservation, completeness, timestamp/source correctness, and latency—not just writing quality.
- Keep private-data/local execution as an option.
- Do not hardcode API keys. Use environment configuration and `.env.example` placeholders; never commit secrets.

Prior testing of local models found:
- Qwen 3.5 9B was coherent but sometimes made unsupported inferences.
- Mimo v2.6 was more faithful to source in a sample but still collapsed ambiguity and made unsupported claims.
- A prior literature-transcript test showed the need to distinguish allegations from established facts and preserve ambiguity.

## Coding-agent workflow

The user is considering Codex as the primary implementation agent.

Recommended workflow:
1. Inspect repository and Git status.
2. Read relevant source files and tests.
3. State a short implementation plan.
4. Implement one milestone cohesively.
5. Add or update tests.
6. Run tests, lint, and formatting.
7. Review the diff for correctness, scope, and accidental changes.
8. Summarise files changed, behaviour added, test results, and remaining risks.
9. Let the user review and commit/push.

Do not claim tests ran if they did not. Do not commit or push without the user's permission. Do not delete or overwrite data or files without checking.

## Immediate instruction for Codex

Start by inspecting repository state and current implementation. Do not rewrite completed phases.

Continue with **Phase 3.3: structured, source-grounded lecture analysis**, using the existing `TranscriptSegment`, `TranscriptChunk`, and `LLMProvider` interfaces.

Before coding:
- Inspect relevant models, repository protocols/implementations, configuration, LLM provider, chunker, API patterns, and test fixtures.
- Propose the smallest sound persistence and API design for analysis results.
- Keep the original transcript immutable.
- Ensure each generated item can cite exact source segment IDs and timestamps.
- Implement in a reviewable batch with tests.

The objective is a reliable learning product, not merely a large amount of generated code.
