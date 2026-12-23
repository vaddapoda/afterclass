"""FastAPI application factory and entrypoint for the Afterclass backend."""

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.repositories.base import LectureRepository
from app.repositories.sqlite import SQLiteLectureRepository
from app.schemas.health import LivenessResponse
from app.services.intelligence.analysis import LectureAnalysisService
from app.services.lectures import LectureService, TranscriptionJobRunner
from app.services.llm.base import LLMProvider
from app.services.llm.factory import build_llm_provider
from app.services.storage import AudioStorageService
from app.services.transcription.base import TranscriptionProvider
from app.services.transcription.factory import build_transcription_provider

logger = logging.getLogger(__name__)
REQUEST_ID_HEADER = "X-Request-ID"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown lifecycle hooks for the application."""
    settings: Settings = app.state.settings
    repository: LectureRepository = app.state.lecture_repository
    storage: AudioStorageService = app.state.audio_storage
    job_runner: TranscriptionJobRunner = app.state.job_runner

    storage.ensure_base_dir()
    await repository.initialize()
    await job_runner.start()

    logger.info(
        "Starting %s v%s (env=%s, db=%s)",
        settings.app_name,
        settings.app_version,
        settings.app_env,
        settings.resolved_database_path,
    )
    try:
        yield
    finally:
        await job_runner.stop()
        await repository.close()
        logger.info("Shutting down %s", settings.app_name)


def create_app(
    settings: Settings | None = None,
    *,
    repository: LectureRepository | None = None,
    transcription_provider: TranscriptionProvider | None = None,
    llm_provider: LLMProvider | None = None,
) -> FastAPI:
    """Create and configure a FastAPI application instance.

    Accepting optional providers and a repository makes it straightforward to inject
    deterministic fakes in automated tests.
    """
    resolved_settings = settings or get_settings()
    configure_logging(level=resolved_settings.log_level, log_format=resolved_settings.log_format)

    lecture_repository = repository or SQLiteLectureRepository(
        resolved_settings.resolved_database_path
    )
    audio_storage = AudioStorageService(
        resolved_settings.resolved_audio_storage_dir,
        max_upload_size_bytes=resolved_settings.max_upload_size_bytes,
        chunk_size_bytes=resolved_settings.upload_chunk_size_bytes,
    )
    stt_provider = transcription_provider or build_transcription_provider(resolved_settings)
    resolved_llm_provider = llm_provider or build_llm_provider(resolved_settings)
    job_runner = TranscriptionJobRunner(
        repository=lecture_repository,
        storage=audio_storage,
        provider=stt_provider,
        default_language=resolved_settings.whisper_language,
    )
    lecture_service = LectureService(
        settings=resolved_settings,
        repository=lecture_repository,
        storage=audio_storage,
        job_runner=job_runner,
    )
    lecture_analysis_service = LectureAnalysisService(
        repository=lecture_repository,
        llm_provider=resolved_llm_provider,
    )

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.debug,
        lifespan=lifespan,
        docs_url="/docs" if not resolved_settings.is_production else None,
        redoc_url="/redoc" if not resolved_settings.is_production else None,
    )
    app.state.settings = resolved_settings
    app.state.lecture_repository = lecture_repository
    app.state.audio_storage = audio_storage
    app.state.transcription_provider = stt_provider
    app.state.llm_provider = resolved_llm_provider
    app.state.job_runner = job_runner
    app.state.lecture_service = lecture_service
    app.state.lecture_analysis_service = lecture_analysis_service

    # Ensure tests and routes calling Depends(get_settings) receive the injected settings.
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: resolved_settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )

    @app.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming_id = request.headers.get(REQUEST_ID_HEADER, "").strip()
        request_id = incoming_id or uuid4().hex
        request.state.request_id = request_id
        token = request_id_ctx.set(request_id)
        started_at = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            duration_ms = (time.perf_counter() - started_at) * 1000
            request_id_ctx.reset(token)

        response.headers[REQUEST_ID_HEADER] = request_id
        logger.info(
            "%s %s -> %s (%.1fms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    register_exception_handlers(app)

    @app.get(
        "/health",
        response_model=LivenessResponse,
        tags=["health"],
        summary="Liveness probe",
        description="Lightweight check indicating the HTTP process is alive.",
    )
    async def liveness_check() -> LivenessResponse:
        return LivenessResponse(status="ok")

    app.include_router(api_router, prefix=resolved_settings.api_v1_prefix)
    return app


app = create_app()
