"""Tests for timestamp-preserving transcript chunking."""

import pytest

from app.models.lecture import TranscriptSegment
from app.services.intelligence.chunking import chunk_transcript


def make_segment(
    index: int,
    start: float,
    end: float,
    text: str,
) -> TranscriptSegment:
    return TranscriptSegment(
        id=f"segment-{index}",
        lecture_id="lecture-1",
        segment_index=index,
        start_time=start,
        end_time=end,
        text=text,
    )


def test_empty_transcript_returns_no_chunks() -> None:
    assert chunk_transcript([]) == []


def test_segments_fit_into_one_chunk() -> None:
    segments = [
        make_segment(0, 0, 5, "Introduction"),
        make_segment(1, 5, 10, "Main explanation"),
    ]

    chunks = chunk_transcript(segments)

    assert len(chunks) == 1
    assert chunks[0].text == "Introduction Main explanation"
    assert chunks[0].start_time == 0
    assert chunks[0].end_time == 10
    assert chunks[0].segment_ids == ("segment-0", "segment-1")


def test_character_limit_creates_new_chunks() -> None:
    segments = [
        make_segment(0, 0, 5, "A" * 10),
        make_segment(1, 5, 10, "B" * 10),
        make_segment(2, 10, 15, "C" * 10),
    ]

    chunks = chunk_transcript(segments, max_chars=21)

    assert len(chunks) == 2
    assert chunks[0].segment_indices == (0, 1)
    assert chunks[1].segment_indices == (2,)


def test_duration_limit_creates_new_chunks() -> None:
    segments = [
        make_segment(0, 0, 60, "First minute"),
        make_segment(1, 60, 120, "Second minute"),
        make_segment(2, 120, 180, "Third minute"),
    ]

    chunks = chunk_transcript(segments, max_duration_seconds=100)

    assert len(chunks) == 3
    assert chunks[0].start_time == 0
    assert chunks[0].end_time == 60
    assert chunks[1].start_time == 60
    assert chunks[1].end_time == 120
    assert chunks[2].start_time == 120
    assert chunks[2].end_time == 180


def test_oversized_segment_is_kept_intact() -> None:
    segments = [
        make_segment(0, 0, 10, "A" * 100),
        make_segment(1, 10, 20, "Short"),
    ]

    chunks = chunk_transcript(segments, max_chars=20)

    assert len(chunks) == 2
    assert chunks[0].text == "A" * 100
    assert chunks[1].text == "Short"


def test_original_segment_order_and_references_are_preserved() -> None:
    segments = [
        make_segment(4, 20, 25, "Fourth"),
        make_segment(5, 25, 30, "Fifth"),
        make_segment(6, 30, 35, "Sixth"),
    ]

    chunks = chunk_transcript(segments, max_chars=100)

    assert chunks[0].segment_indices == (4, 5, 6)
    assert chunks[0].segment_ids == (
        "segment-4",
        "segment-5",
        "segment-6",
    )


def test_chunk_indexes_are_sequential() -> None:
    segments = [
        make_segment(0, 0, 5, "A" * 10),
        make_segment(1, 5, 10, "B" * 10),
        make_segment(2, 10, 15, "C" * 10),
    ]

    chunks = chunk_transcript(segments, max_chars=10)

    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2]


def test_chunk_duration_is_calculated_correctly() -> None:
    segments = [
        make_segment(0, 12.5, 18.5, "Explanation"),
    ]

    chunk = chunk_transcript(segments)[0]

    assert chunk.duration_seconds == 6.0


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"max_chars": 0}, "max_chars"),
        ({"max_chars": -1}, "max_chars"),
        ({"max_duration_seconds": 0}, "max_duration_seconds"),
        ({"max_duration_seconds": -1}, "max_duration_seconds"),
    ],
)
def test_invalid_limits_are_rejected(
    kwargs: dict[str, int | float],
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        chunk_transcript([], **kwargs)
