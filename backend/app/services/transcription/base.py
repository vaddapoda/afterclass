"""Abstract transcription provider interface and normalized output models."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class TranscriptionError(RuntimeError):
    """Domain error raised when a speech-to-text provider cannot complete a job."""

    def __init__(self, message: str, *, code: str = "transcription_failed") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True, slots=True)
class TranscriptionMetrics:
    """Timing and caching diagnostics captured during a transcription call."""

    model_load_seconds: float
    model_cache_hit: bool
    inference_seconds: float


def compute_real_time_factor(
    inference_seconds: float,
    audio_duration_seconds: float | None,
) -> float | None:
    """Return Real-Time Factor (inference / audio duration), or None if undefined."""
    if audio_duration_seconds is None or audio_duration_seconds <= 0:
        return None
    return round(inference_seconds / audio_duration_seconds, 4)


@dataclass(frozen=True, slots=True)
class TranscriptionSegment:
    """Normalized timestamped segment returned by any STT provider."""

    start_time: float
    end_time: float
    text: str
    speaker: str | None = None
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    compression_ratio: float | None = None


@dataclass(frozen=True, slots=True)
class TranscriptionResult:
    """Complete output of a single transcription run."""

    provider: str
    model: str
    language: str | None
    segments: list[TranscriptionSegment]
    metrics: TranscriptionMetrics | None = None


class TranscriptionProvider(Protocol):
    """Provider-independent contract for local or cloud transcription engines."""

    @property
    def provider_name(self) -> str:
        """Stable identifier for the provider (e.g. ``mlx_whisper``)."""

    @property
    def model_name(self) -> str:
        """Configured model identifier."""

    def transcribe(
        self,
        audio_path: Path,
        *,
        language: str | None = None,
    ) -> TranscriptionResult:
        """Transcribe an audio file synchronously (call via asyncio.to_thread)."""
