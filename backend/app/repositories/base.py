"""Abstract repository contracts to keep persistence swappable (SQLite -> PostgreSQL)."""

from datetime import datetime
from typing import Protocol

from app.models.lecture import Lecture, LectureStatus, TranscriptSegment


class LectureRepository(Protocol):
    """Async persistence interface for lectures and transcript segments."""

    async def initialize(self) -> None:
        """Create schema/indexes if missing and prepare connections."""

    async def close(self) -> None:
        """Release any open database resources."""

    async def create_lecture(self, lecture: Lecture) -> Lecture:
        """Persist a newly uploaded lecture record."""

    async def get_lecture(self, lecture_id: str) -> Lecture | None:
        """Fetch a single lecture by ID, or None if not found."""

    async def list_lectures(self) -> list[Lecture]:
        """Return all lectures ordered newest first."""

    async def update_status(
        self,
        lecture_id: str,
        status: LectureStatus,
        *,
        error_message: str | None = None,
        stt_provider: str | None = None,
        transcription_model: str | None = None,
        language: str | None = None,
        transcription_started_at: datetime | None = None,
        transcription_completed_at: datetime | None = None,
        update_provider_fields: bool = False,
        update_timestamps: bool = False,
    ) -> Lecture | None:
        """Update job state metadata for a lecture and return the updated record."""

    async def replace_transcript(
        self,
        lecture_id: str,
        segments: list[TranscriptSegment],
        *,
        stt_provider: str,
        transcription_model: str,
        language: str | None,
        completed_at: datetime,
    ) -> Lecture | None:
        """Atomically replace transcript segments and mark the lecture completed."""

    async def get_transcript_segments(self, lecture_id: str) -> list[TranscriptSegment]:
        """Return ordered transcript segments for a lecture."""

    async def delete_lecture(self, lecture_id: str) -> bool:
        """Delete a lecture and its transcript segments. Returns True if deleted."""

    async def fail_in_flight_jobs(self, message: str) -> int:
        """Mark jobs left in queued/processing after an abrupt shutdown as failed."""
