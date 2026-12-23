"""Pydantic schemas for lecture upload, status, transcript, and deletion APIs."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.lecture import Lecture, LectureStatus, TranscriptSegment


class LectureResponse(BaseModel):
    """External representation of a lecture record and its processing status."""

    model_config = ConfigDict(from_attributes=True)

    id: str = Field(..., description="Unique lecture identifier.")
    original_filename: str = Field(..., description="Sanitized original filename from upload.")
    content_type: str = Field(..., description="Validated MIME content type.")
    extension: str = Field(..., description="Normalized file extension without leading dot.")
    file_size_bytes: int = Field(..., ge=0, description="Stored audio file size in bytes.")
    duration_seconds: float | None = Field(
        default=None,
        ge=0,
        description="Audio duration in seconds when detected via ffprobe.",
    )
    status: LectureStatus = Field(..., description="Current ingestion/transcription job status.")
    error_message: str | None = Field(
        default=None,
        description="Human-readable failure reason when status is failed.",
    )
    stt_provider: str | None = Field(default=None, description="Speech-to-text provider used.")
    transcription_model: str | None = Field(default=None, description="Model identifier used.")
    language: str | None = Field(default=None, description="Detected or configured language code.")
    created_at: datetime = Field(..., description="UTC upload timestamp.")
    updated_at: datetime = Field(..., description="UTC last-updated timestamp.")
    transcription_started_at: datetime | None = None
    transcription_completed_at: datetime | None = None

    @classmethod
    def from_domain(cls, lecture: Lecture) -> "LectureResponse":
        return cls(
            id=lecture.id,
            original_filename=lecture.original_filename,
            content_type=lecture.content_type,
            extension=lecture.extension,
            file_size_bytes=lecture.file_size_bytes,
            duration_seconds=lecture.duration_seconds,
            status=lecture.status,
            error_message=lecture.error_message,
            stt_provider=lecture.stt_provider,
            transcription_model=lecture.transcription_model,
            language=lecture.language,
            created_at=lecture.created_at,
            updated_at=lecture.updated_at,
            transcription_started_at=lecture.transcription_started_at,
            transcription_completed_at=lecture.transcription_completed_at,
        )


class LectureListResponse(BaseModel):
    """Paginated/envelope response for listing uploaded lectures."""

    lectures: list[LectureResponse]
    total: int = Field(..., ge=0)


class TranscriptSegmentResponse(BaseModel):
    """Single ordered, timestamped transcript segment."""

    id: str
    segment_index: int = Field(..., ge=0, description="Zero-based stable ordering index.")
    start_time: float = Field(..., ge=0, description="Segment start offset in seconds.")
    end_time: float = Field(..., ge=0, description="Segment end offset in seconds.")
    text: str
    speaker: str | None = Field(
        default=None,
        description="Optional speaker label (reserved for future diarisation).",
    )

    @classmethod
    def from_domain(cls, segment: TranscriptSegment) -> "TranscriptSegmentResponse":
        return cls(
            id=segment.id,
            segment_index=segment.segment_index,
            start_time=segment.start_time,
            end_time=segment.end_time,
            text=segment.text,
            speaker=segment.speaker,
        )


class TranscriptResponse(BaseModel):
    """Complete timestamped transcript for a completed lecture."""

    lecture_id: str
    status: LectureStatus
    stt_provider: str | None = None
    transcription_model: str | None = None
    language: str | None = None
    duration_seconds: float | None = None
    segments: list[TranscriptSegmentResponse]
    full_text: str


class TranscriptionJobResponse(BaseModel):
    """Response returned when a lecture transcription job is queued or retried."""

    lecture: LectureResponse
    message: str


class DeleteLectureResponse(BaseModel):
    """Confirmation returned after deleting a lecture and its local files."""

    deleted: bool
    lecture_id: str
