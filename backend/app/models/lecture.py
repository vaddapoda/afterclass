"""Domain models for uploaded lectures and timestamped transcripts."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class LectureStatus(StrEnum):
    """Lifecycle states for lecture ingestion and transcription jobs."""

    UPLOADED = "uploaded"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(slots=True)
class Lecture:
    """Metadata and transcription job state for an uploaded lecture audio file."""

    id: str
    original_filename: str
    stored_filename: str
    storage_path: str
    content_type: str
    extension: str
    file_size_bytes: int
    duration_seconds: float | None
    status: LectureStatus
    error_message: str | None
    stt_provider: str | None
    transcription_model: str | None
    language: str | None
    created_at: datetime
    updated_at: datetime
    transcription_started_at: datetime | None = None
    transcription_completed_at: datetime | None = None


@dataclass(slots=True)
class TranscriptSegment:
    """Single ordered, timestamped segment of a lecture transcript.

    ``speaker`` is nullable to keep the schema ready for future speaker diarisation
    without requiring migrations or contract changes.

    Raw decoder diagnostics (``avg_logprob``, ``no_speech_prob``,
    ``compression_ratio``) are stored verbatim when provided by the STT engine
    so future confidence-analysis features can consume them without re-running
    transcription.
    """

    id: str
    lecture_id: str
    segment_index: int
    start_time: float
    end_time: float
    text: str
    speaker: str | None = None
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    compression_ratio: float | None = None
