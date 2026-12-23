"""Timestamp-preserving transcript chunking."""

from dataclasses import dataclass

from app.models.lecture import TranscriptSegment


@dataclass(frozen=True, slots=True)
class TranscriptChunk:
    """A contiguous group of transcript segments with source references."""

    chunk_index: int
    start_time: float
    end_time: float
    text: str
    segment_ids: tuple[str, ...]
    segment_indices: tuple[int, ...]

    @property
    def duration_seconds(self) -> float:
        """Duration covered by this chunk."""
        return self.end_time - self.start_time


def chunk_transcript(
    segments: list[TranscriptSegment],
    *,
    max_chars: int = 4000,
    max_duration_seconds: float = 300.0,
) -> list[TranscriptChunk]:
    """Group consecutive transcript segments without losing source timestamps.

    A chunk is closed before adding a segment that would exceed either limit.
    Individual segments are never split, even when they exceed a limit.
    Empty transcripts return an empty list.
    """
    if max_chars < 1:
        raise ValueError("max_chars must be greater than zero.")

    if max_duration_seconds <= 0:
        raise ValueError("max_duration_seconds must be greater than zero.")

    if not segments:
        return []

    chunks: list[TranscriptChunk] = []
    current: list[TranscriptSegment] = []
    current_chars = 0

    def build_chunk(
        chunk_segments: list[TranscriptSegment],
        chunk_index: int,
    ) -> TranscriptChunk:
        return TranscriptChunk(
            chunk_index=chunk_index,
            start_time=chunk_segments[0].start_time,
            end_time=chunk_segments[-1].end_time,
            text=" ".join(segment.text.strip() for segment in chunk_segments),
            segment_ids=tuple(segment.id for segment in chunk_segments),
            segment_indices=tuple(segment.segment_index for segment in chunk_segments),
        )

    for segment in segments:
        segment_text = segment.text.strip()
        added_chars = len(segment_text) + (1 if current else 0)

        if current:
            proposed_chars = current_chars + added_chars
            proposed_duration = segment.end_time - current[0].start_time

            if proposed_chars > max_chars or proposed_duration > max_duration_seconds:
                chunks.append(build_chunk(current, len(chunks)))
                current = []
                current_chars = 0
                added_chars = len(segment_text)

        current.append(segment)
        current_chars += added_chars

    if current:
        chunks.append(build_chunk(current, len(chunks)))

    return chunks
