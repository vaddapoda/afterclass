"""Domain model for immutable, versioned lecture-analysis runs."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class LectureAnalysis:
    """A persisted analysis generated from one immutable transcript revision."""

    id: str
    lecture_id: str
    schema_version: str
    prompt_version: str
    llm_provider: str
    llm_model: str
    transcript_sha256: str
    source_segment_count: int
    created_at: datetime
    content_json: str
