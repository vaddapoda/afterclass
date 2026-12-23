"""Local Apple Silicon speech-to-text provider powered by MLX Whisper."""

import logging
import math
import os
import threading
import time
from pathlib import Path
from typing import Any

from app.processors.audio import build_subprocess_env_with_ffmpeg, resolve_executable
from app.services.transcription.base import (
    TranscriptionError,
    TranscriptionMetrics,
    TranscriptionResult,
    TranscriptionSegment,
)

logger = logging.getLogger(__name__)


def _optional_finite_float(value: object) -> float | None:
    """Convert raw numeric decoder diagnostics to float, returning None if invalid."""
    if value is None or isinstance(value, bool):
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return numeric if math.isfinite(numeric) else None


class MLXWhisperProvider:
    """Runs Whisper inference locally on Apple Silicon using ``mlx-whisper``.

    Model weights are loaded lazily on first transcription and held in MLX's
    in-process ``ModelHolder`` cache so subsequent requests reuse the loaded
    model without reloading from disk.

    No cloud fallback is performed if local transcription fails.
    """

    def __init__(
        self,
        *,
        model_name: str,
        allow_model_download: bool = False,
        ffmpeg_path: str | None = None,
        initial_prompt: str | None = None,
    ) -> None:
        self._model_name = model_name
        self._allow_model_download = allow_model_download
        self._ffmpeg_path = ffmpeg_path
        normalized_prompt = initial_prompt.strip() if initial_prompt else ""
        self._initial_prompt = normalized_prompt or None
        self._load_lock = threading.Lock()
        self._inference_lock = threading.Lock()
        self._loaded_model_ref: str | None = None

    @property
    def provider_name(self) -> str:
        return "mlx_whisper"

    @property
    def model_name(self) -> str:
        return self._model_name

    def _resolve_model_path(self) -> str:
        """Return a local path when cached/local, or raise if downloads are disabled."""
        local_candidate = Path(self._model_name).expanduser()
        if local_candidate.exists():
            return str(local_candidate.resolve())

        if self._allow_model_download:
            return self._model_name

        # Check the local Hugging Face cache without making any network requests.
        try:
            from huggingface_hub import snapshot_download
            from huggingface_hub.errors import LocalEntryNotFoundError
        except ImportError as exc:
            raise TranscriptionError(
                "MLX Whisper dependencies are missing (huggingface_hub not installed). "
                "Install optional extra: pip install -e './backend[mlx]'.",
                code="stt_dependency_missing",
            ) from exc

        try:
            cached_path = snapshot_download(
                repo_id=self._model_name,
                local_files_only=True,
            )
            return cached_path
        except (LocalEntryNotFoundError, FileNotFoundError, OSError) as exc:
            raise TranscriptionError(
                f"Whisper model '{self._model_name}' is not available locally and automatic "
                "downloads are disabled (WHISPER_ALLOW_MODEL_DOWNLOAD=false). "
                "Set WHISPER_ALLOW_MODEL_DOWNLOAD=true to allow downloading it once from "
                "Hugging Face Hub, or point WHISPER_MODEL to a local model directory.",
                code="model_not_cached",
            ) from exc

    def _ensure_model_loaded(self, model_ref: str) -> tuple[float, bool]:
        """Load and cache the MLX Whisper model once per process (thread-safe).

        Returns ``(model_load_seconds, cache_hit)``.
        """
        if self._loaded_model_ref == model_ref:
            return 0.0, True

        with self._load_lock:
            if self._loaded_model_ref == model_ref:
                return 0.0, True
            try:
                import mlx.core as mx
                from mlx_whisper.transcribe import ModelHolder
            except ImportError as exc:
                raise TranscriptionError(
                    "mlx-whisper is not installed in this environment. "
                    "Install it on Apple Silicon with: pip install -e './backend[mlx]'.",
                    code="stt_dependency_missing",
                ) from exc

            logger.info(
                "Loading MLX Whisper model into memory: %s",
                self._model_name,
                extra={"model": self._model_name, "model_cache_hit": False},
            )
            load_started = time.perf_counter()
            try:
                ModelHolder.get_model(model_ref, mx.float16)
                self._synchronize_gpu(mx)
            except Exception as exc:
                raise TranscriptionError(
                    f"Failed to load MLX Whisper model '{self._model_name}': {exc}",
                    code="model_load_failed",
                ) from exc
            load_seconds = round(time.perf_counter() - load_started, 4)
            self._loaded_model_ref = model_ref
            logger.info(
                "MLX Whisper model cached in memory: %s (load=%.3fs)",
                self._model_name,
                load_seconds,
                extra={
                    "model": self._model_name,
                    "model_load_seconds": load_seconds,
                    "model_cache_hit": False,
                },
            )
            return load_seconds, False

    @staticmethod
    def _synchronize_gpu(mx_module: Any) -> None:
        """Synchronize queued MLX Metal operations so timings reflect real execution."""
        sync_fn = getattr(mx_module, "synchronize", None)
        if callable(sync_fn):
            sync_fn()

    def _normalize_segments(self, raw_segments: list[dict[str, Any]]) -> list[TranscriptionSegment]:
        """Convert raw Whisper segment dicts into ordered, validated segments."""
        segments: list[TranscriptionSegment] = []
        for item in raw_segments:
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            start = max(0.0, float(item.get("start", 0.0)))
            end = max(start, float(item.get("end", start)))
            segments.append(
                TranscriptionSegment(
                    start_time=round(start, 3),
                    end_time=round(end, 3),
                    text=text,
                    speaker=None,
                    avg_logprob=_optional_finite_float(item.get("avg_logprob")),
                    no_speech_prob=_optional_finite_float(item.get("no_speech_prob")),
                    compression_ratio=_optional_finite_float(item.get("compression_ratio")),
                )
            )
        return segments

    def transcribe(
        self,
        audio_path: Path,
        *,
        language: str | None = None,
    ) -> TranscriptionResult:
        """Run local Whisper transcription on ``audio_path`` using Apple Silicon Metal."""
        if not audio_path.is_file():
            raise TranscriptionError(
                f"Audio file not found for transcription: {audio_path.name}",
                code="audio_file_missing",
            )

        ffmpeg_exec = resolve_executable("ffmpeg", self._ffmpeg_path)
        if ffmpeg_exec is None:
            raise TranscriptionError(
                "ffmpeg is required by MLX Whisper to decode audio files, but was not found. "
                "Install it (e.g. `brew install ffmpeg`) or set FFMPEG_PATH.",
                code="ffmpeg_missing",
            )

        model_ref = self._resolve_model_path()

        try:
            import mlx_whisper
        except ImportError as exc:
            raise TranscriptionError(
                "mlx-whisper is not installed in this environment. "
                "Install it on Apple Silicon with: pip install -e './backend[mlx]'.",
                code="stt_dependency_missing",
            ) from exc

        # Serialize inference and temporary PATH adjustment for thread safety
        # and to avoid concurrent Metal GPU contention on unified memory.
        with self._inference_lock:
            model_load_seconds, model_cache_hit = self._ensure_model_loaded(model_ref)
            env_with_ffmpeg = build_subprocess_env_with_ffmpeg(ffmpeg_exec)
            original_path = os.environ.get("PATH")
            os.environ["PATH"] = env_with_ffmpeg["PATH"]

            kwargs: dict[str, Any] = {
                "path_or_hf_repo": model_ref,
                "verbose": False,
            }
            if language:
                kwargs["language"] = language
            if self._initial_prompt:
                kwargs["initial_prompt"] = self._initial_prompt

            logger.info(
                "Starting MLX Whisper transcription (model=%s, language=%s, "
                "cache_hit=%s, has_initial_prompt=%s)",
                self._model_name,
                language or "auto",
                model_cache_hit,
                self._initial_prompt is not None,
                extra={
                    "model": self._model_name,
                    "language": language or "auto",
                    "model_cache_hit": model_cache_hit,
                    "has_initial_prompt": self._initial_prompt is not None,
                },
            )
            inference_started = time.perf_counter()
            try:
                raw_result = mlx_whisper.transcribe(str(audio_path), **kwargs)
                import mlx.core as mx

                self._synchronize_gpu(mx)
            except Exception as exc:
                raise TranscriptionError(
                    f"Local Whisper transcription failed: {exc}",
                    code="transcription_inference_failed",
                ) from exc
            finally:
                if original_path is None:
                    os.environ.pop("PATH", None)
                else:
                    os.environ["PATH"] = original_path
            inference_seconds = round(time.perf_counter() - inference_started, 4)

        raw_segments = raw_result.get("segments") or []
        segments = self._normalize_segments(raw_segments)

        # Fallback if a model returned top-level text with no segment breakdown.
        if not segments:
            fallback_text = str(raw_result.get("text", "")).strip()
            if fallback_text:
                segments = [TranscriptionSegment(start_time=0.0, end_time=0.0, text=fallback_text)]

        detected_language = raw_result.get("language") or language
        metrics = TranscriptionMetrics(
            model_load_seconds=model_load_seconds,
            model_cache_hit=model_cache_hit,
            inference_seconds=inference_seconds,
        )
        return TranscriptionResult(
            provider=self.provider_name,
            model=self._model_name,
            language=str(detected_language) if detected_language else None,
            segments=segments,
            metrics=metrics,
        )
