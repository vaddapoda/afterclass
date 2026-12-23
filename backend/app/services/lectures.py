"""Lecture ingestion, background transcription queue, and transcript services."""

import asyncio
import logging
import time
from contextlib import suppress
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import uuid4

from fastapi import UploadFile

from app.core.config import Settings
from app.core.errors import AppError
from app.models.lecture import Lecture, LectureStatus, TranscriptSegment
from app.processors.audio import probe_audio_duration, validate_audio_upload_metadata
from app.repositories.base import LectureRepository
from app.services.storage import AudioStorageService
from app.services.transcription.base import (
    TranscriptionError,
    TranscriptionProvider,
    compute_real_time_factor,
)

logger = logging.getLogger(__name__)


class TranscriptionJobRunner:
    """In-process sequential background worker for local transcription jobs.

    Running a single worker loop avoids concurrent Metal GPU contention on
    Apple Silicon while keeping uploads and HTTP requests non-blocking. Job
    state is persisted in the repository so restarts never lose status history.
    """

    def __init__(
        self,
        *,
        repository: LectureRepository,
        storage: AudioStorageService,
        provider: TranscriptionProvider,
        default_language: str | None = None,
    ) -> None:
        self._repository = repository
        self._storage = storage
        self._provider = provider
        self._default_language = default_language
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._enqueued_ids: set[str] = set()
        self._worker_task: asyncio.Task[None] | None = None
        self._started = False

    async def start(self) -> None:
        """Start the background worker task and recover interrupted jobs."""
        if self._started:
            return
        recovered = await self._repository.fail_in_flight_jobs(
            "Transcription was interrupted by a backend restart. You can retry it."
        )
        if recovered:
            logger.warning("Recovered %d interrupted transcription job(s) as failed", recovered)
        self._started = True
        self._worker_task = asyncio.create_task(self._worker_loop(), name="transcription-worker")
        logger.info(
            "Transcription worker started (provider=%s, model=%s)",
            self._provider.provider_name,
            self._provider.model_name,
        )

    async def stop(self) -> None:
        """Stop the worker gracefully on application shutdown."""
        if not self._started:
            return
        self._started = False
        if self._worker_task is not None:
            self._worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._worker_task
            self._worker_task = None
        self._enqueued_ids.clear()
        logger.info("Transcription worker stopped")

    async def enqueue(self, lecture_id: str) -> None:
        """Schedule a lecture ID for sequential background transcription."""
        if lecture_id in self._enqueued_ids:
            return
        self._enqueued_ids.add(lecture_id)
        await self._queue.put(lecture_id)

    async def wait_until_idle(self) -> None:
        """Wait for all currently queued jobs to complete (useful in tests)."""
        await self._queue.join()

    async def _worker_loop(self) -> None:
        while True:
            lecture_id = await self._queue.get()
            try:
                await self._process_job(lecture_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Unexpected error in transcription worker for %s", lecture_id)
            finally:
                self._enqueued_ids.discard(lecture_id)
                self._queue.task_done()

    async def _process_job(self, lecture_id: str) -> None:
        lecture = await self._repository.get_lecture(lecture_id)
        if lecture is None:
            logger.info("Skipping transcription for deleted lecture %s", lecture_id)
            return

        started_at = datetime.now(tz=UTC)
        job_started_perf = time.perf_counter()
        await self._repository.update_status(
            lecture_id,
            LectureStatus.PROCESSING,
            error_message=None,
            stt_provider=self._provider.provider_name,
            transcription_model=self._provider.model_name,
            language=self._default_language,
            transcription_started_at=started_at,
            transcription_completed_at=None,
            update_provider_fields=True,
            update_timestamps=True,
        )
        logger.info(
            "Processing transcription job for lecture %s",
            lecture_id,
            extra={
                "lecture_id": lecture_id,
                "model": self._provider.model_name,
                "audio_duration_seconds": lecture.duration_seconds,
            },
        )

        try:
            audio_path = self._storage.resolve_safe_path(lecture.stored_filename)
            result = await asyncio.to_thread(
                self._provider.transcribe,
                audio_path,
                language=self._default_language,
            )
            segments = [
                TranscriptSegment(
                    id=uuid4().hex,
                    lecture_id=lecture_id,
                    segment_index=index,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    text=seg.text,
                    speaker=seg.speaker,
                    avg_logprob=seg.avg_logprob,
                    no_speech_prob=seg.no_speech_prob,
                    compression_ratio=seg.compression_ratio,
                )
                for index, seg in enumerate(result.segments)
            ]
            completed_at = datetime.now(tz=UTC)
            updated = await self._repository.replace_transcript(
                lecture_id,
                segments,
                stt_provider=result.provider,
                transcription_model=result.model,
                language=result.language,
                completed_at=completed_at,
            )
            if updated is None:
                logger.info("Lecture %s was deleted before transcript commit", lecture_id)
                return

            total_job_seconds = round(time.perf_counter() - job_started_perf, 4)
            metrics = result.metrics
            inference_seconds = metrics.inference_seconds if metrics is not None else None
            model_load_seconds = metrics.model_load_seconds if metrics is not None else None
            model_cache_hit = metrics.model_cache_hit if metrics is not None else None
            rtf = (
                compute_real_time_factor(inference_seconds, lecture.duration_seconds)
                if inference_seconds is not None
                else None
            )

            logger.info(
                "Completed transcription for lecture %s "
                "(model=%s, language=%s, segments=%d, audio=%s, load=%s, "
                "cache_hit=%s, inference=%s, job=%.3fs, rtf=%s)",
                lecture_id,
                result.model,
                result.language or "unknown",
                len(segments),
                (
                    f"{lecture.duration_seconds:.2f}s"
                    if lecture.duration_seconds is not None
                    else "n/a"
                ),
                f"{model_load_seconds:.3f}s" if model_load_seconds is not None else "n/a",
                model_cache_hit,
                f"{inference_seconds:.3f}s" if inference_seconds is not None else "n/a",
                total_job_seconds,
                f"{rtf:.4f}" if rtf is not None else "n/a",
                extra={
                    "lecture_id": lecture_id,
                    "provider": result.provider,
                    "model": result.model,
                    "language": result.language,
                    "segment_count": len(segments),
                    "audio_duration_seconds": lecture.duration_seconds,
                    "model_load_seconds": model_load_seconds,
                    "model_cache_hit": model_cache_hit,
                    "inference_seconds": inference_seconds,
                    "total_job_seconds": total_job_seconds,
                    "rtf": rtf,
                },
            )
        except TranscriptionError as exc:
            logger.warning(
                "Transcription failed for lecture %s (code=%s): %s",
                lecture_id,
                exc.code,
                exc.message,
            )
            await self._repository.update_status(
                lecture_id,
                LectureStatus.FAILED,
                error_message=exc.message,
            )
        except Exception:
            logger.exception("Unhandled transcription failure for lecture %s", lecture_id)
            await self._repository.update_status(
                lecture_id,
                LectureStatus.FAILED,
                error_message="Unexpected error during transcription. Check backend logs.",
            )


class LectureService:
    """Application service coordinating lecture storage, metadata, and jobs."""

    def __init__(
        self,
        *,
        settings: Settings,
        repository: LectureRepository,
        storage: AudioStorageService,
        job_runner: TranscriptionJobRunner,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._storage = storage
        self._job_runner = job_runner

    async def upload_lecture(
        self,
        upload: UploadFile,
        *,
        auto_transcribe: bool = False,
    ) -> Lecture:
        """Validate, stream to local storage, persist metadata, and optionally queue."""
        display_name, extension, canonical_mime = validate_audio_upload_metadata(
            filename=upload.filename,
            content_type=upload.content_type,
            allowed_extensions=self._settings.allowed_audio_extensions,
        )

        lecture_id = uuid4().hex
        stored_filename, saved_path, file_size_bytes = await self._storage.save_upload(
            upload,
            lecture_id=lecture_id,
            extension=extension,
        )

        duration_seconds = await probe_audio_duration(
            saved_path,
            ffprobe_path=self._settings.ffprobe_path,
        )
        now = datetime.now(tz=UTC)
        lecture = Lecture(
            id=lecture_id,
            original_filename=display_name,
            stored_filename=stored_filename,
            storage_path=str(saved_path),
            content_type=canonical_mime,
            extension=extension,
            file_size_bytes=file_size_bytes,
            duration_seconds=duration_seconds,
            status=LectureStatus.UPLOADED,
            error_message=None,
            stt_provider=None,
            transcription_model=None,
            language=None,
            created_at=now,
            updated_at=now,
        )

        try:
            await self._repository.create_lecture(lecture)
        except Exception:
            self._storage.delete_file(stored_filename)
            raise

        logger.info(
            "Uploaded lecture %s (%s, %d bytes, duration=%s)",
            lecture.id,
            lecture.original_filename,
            lecture.file_size_bytes,
            lecture.duration_seconds,
        )

        if auto_transcribe:
            return await self.start_transcription(lecture.id)
        return lecture

    async def list_lectures(self) -> list[Lecture]:
        return await self._repository.list_lectures()

    async def get_lecture(self, lecture_id: str) -> Lecture:
        lecture = await self._repository.get_lecture(lecture_id)
        if lecture is None:
            raise AppError(
                f"Lecture '{lecture_id}' was not found.",
                status_code=HTTPStatus.NOT_FOUND,
                code="lecture_not_found",
            )
        return lecture

    async def start_transcription(self, lecture_id: str) -> Lecture:
        lecture = await self.get_lecture(lecture_id)
        if lecture.status in {LectureStatus.QUEUED, LectureStatus.PROCESSING}:
            raise AppError(
                f"Transcription is already {lecture.status.value} for this lecture.",
                status_code=HTTPStatus.CONFLICT,
                code="transcription_already_active",
            )

        updated = await self._repository.update_status(
            lecture_id,
            LectureStatus.QUEUED,
            error_message=None,
            stt_provider=self._settings.stt_provider,
            transcription_model=self._settings.whisper_model,
            language=self._settings.whisper_language,
            transcription_started_at=None,
            transcription_completed_at=None,
            update_provider_fields=True,
            update_timestamps=True,
        )
        if updated is None:
            raise AppError(
                f"Lecture '{lecture_id}' was not found.",
                status_code=HTTPStatus.NOT_FOUND,
                code="lecture_not_found",
            )
        await self._job_runner.enqueue(lecture_id)
        logger.info("Queued transcription job for lecture %s", lecture_id)
        return updated

    async def get_transcript(self, lecture_id: str) -> tuple[Lecture, list[TranscriptSegment]]:
        lecture = await self.get_lecture(lecture_id)
        if lecture.status != LectureStatus.COMPLETED:
            raise AppError(
                f"Transcript is not available while lecture status is '{lecture.status.value}'.",
                status_code=HTTPStatus.CONFLICT,
                code="transcript_not_ready",
                details={"status": lecture.status.value},
            )
        segments = await self._repository.get_transcript_segments(lecture_id)
        return lecture, segments

    async def delete_lecture(self, lecture_id: str) -> None:
        lecture = await self.get_lecture(lecture_id)
        if lecture.status == LectureStatus.PROCESSING:
            raise AppError(
                "Cannot delete a lecture while transcription is actively processing.",
                status_code=HTTPStatus.CONFLICT,
                code="lecture_processing",
            )

        deleted = await self._repository.delete_lecture(lecture_id)
        if not deleted:
            raise AppError(
                f"Lecture '{lecture_id}' was not found.",
                status_code=HTTPStatus.NOT_FOUND,
                code="lecture_not_found",
            )
        self._storage.delete_file(lecture.stored_filename)
        logger.info("Deleted lecture %s", lecture_id)
