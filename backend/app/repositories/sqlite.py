"""Async SQLite implementation of LectureRepository using aiosqlite."""

from datetime import UTC, datetime
from pathlib import Path

import aiosqlite

from app.models.analysis import LectureAnalysis
from app.models.lecture import Lecture, LectureStatus, TranscriptSegment

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS lectures (
    id TEXT PRIMARY KEY,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL UNIQUE,
    storage_path TEXT NOT NULL,
    content_type TEXT NOT NULL,
    extension TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    duration_seconds REAL,
    status TEXT NOT NULL,
    error_message TEXT,
    stt_provider TEXT,
    transcription_model TEXT,
    language TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    transcription_started_at TEXT,
    transcription_completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_lectures_created_at
    ON lectures (created_at DESC);

CREATE TABLE IF NOT EXISTS transcript_segments (
    id TEXT PRIMARY KEY,
    lecture_id TEXT NOT NULL,
    segment_index INTEGER NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL NOT NULL,
    text TEXT NOT NULL,
    speaker TEXT,
    avg_logprob REAL,
    no_speech_prob REAL,
    compression_ratio REAL,
    FOREIGN KEY (lecture_id) REFERENCES lectures (id) ON DELETE CASCADE,
    UNIQUE (lecture_id, segment_index)
);

CREATE INDEX IF NOT EXISTS idx_transcript_segments_lecture_order
    ON transcript_segments (lecture_id, segment_index ASC);

CREATE TABLE IF NOT EXISTS lecture_analyses (
    id TEXT PRIMARY KEY,
    lecture_id TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    llm_provider TEXT NOT NULL,
    llm_model TEXT NOT NULL,
    transcript_sha256 TEXT NOT NULL,
    source_segment_count INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    content_json TEXT NOT NULL,
    FOREIGN KEY (lecture_id) REFERENCES lectures (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_lecture_analyses_lecture_created
    ON lecture_analyses (lecture_id, created_at DESC);
"""

_SEGMENT_DIAGNOSTIC_COLUMNS: tuple[tuple[str, str], ...] = (
    ("avg_logprob", "REAL"),
    ("no_speech_prob", "REAL"),
    ("compression_ratio", "REAL"),
)


def _dt_to_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()


def _iso_to_dt(value: str | None) -> datetime | None:
    if value is None:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _row_to_lecture(row: aiosqlite.Row) -> Lecture:
    return Lecture(
        id=row["id"],
        original_filename=row["original_filename"],
        stored_filename=row["stored_filename"],
        storage_path=row["storage_path"],
        content_type=row["content_type"],
        extension=row["extension"],
        file_size_bytes=row["file_size_bytes"],
        duration_seconds=row["duration_seconds"],
        status=LectureStatus(row["status"]),
        error_message=row["error_message"],
        stt_provider=row["stt_provider"],
        transcription_model=row["transcription_model"],
        language=row["language"],
        created_at=_iso_to_dt(row["created_at"]) or datetime.now(tz=UTC),
        updated_at=_iso_to_dt(row["updated_at"]) or datetime.now(tz=UTC),
        transcription_started_at=_iso_to_dt(row["transcription_started_at"]),
        transcription_completed_at=_iso_to_dt(row["transcription_completed_at"]),
    )


def _row_to_segment(row: aiosqlite.Row) -> TranscriptSegment:
    return TranscriptSegment(
        id=row["id"],
        lecture_id=row["lecture_id"],
        segment_index=row["segment_index"],
        start_time=row["start_time"],
        end_time=row["end_time"],
        text=row["text"],
        speaker=row["speaker"],
        avg_logprob=row["avg_logprob"],
        no_speech_prob=row["no_speech_prob"],
        compression_ratio=row["compression_ratio"],
    )


def _row_to_analysis(row: aiosqlite.Row) -> LectureAnalysis:
    return LectureAnalysis(
        id=row["id"],
        lecture_id=row["lecture_id"],
        schema_version=row["schema_version"],
        prompt_version=row["prompt_version"],
        llm_provider=row["llm_provider"],
        llm_model=row["llm_model"],
        transcript_sha256=row["transcript_sha256"],
        source_segment_count=row["source_segment_count"],
        created_at=_iso_to_dt(row["created_at"]) or datetime.now(tz=UTC),
        content_json=row["content_json"],
    )


class SQLiteLectureRepository:
    """SQLite-backed LectureRepository suitable for local single-node deployments."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path
        self._conn: aiosqlite.Connection | None = None

    def _require_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("SQLiteLectureRepository has not been initialized.")
        return self._conn

    async def initialize(self) -> None:
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(self._database_path)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON;")
        await conn.execute("PRAGMA journal_mode = WAL;")
        await conn.execute("PRAGMA busy_timeout = 5000;")
        await conn.executescript(_SCHEMA_SQL)
        await self._ensure_segment_diagnostic_columns(conn)
        await conn.commit()
        self._conn = conn

    @staticmethod
    async def _ensure_segment_diagnostic_columns(conn: aiosqlite.Connection) -> None:
        """Add nullable diagnostic columns to pre-existing Phase 2 SQLite databases."""
        async with conn.execute("PRAGMA table_info(transcript_segments)") as cursor:
            existing_columns = {row["name"] for row in await cursor.fetchall()}
        for col_name, col_type in _SEGMENT_DIAGNOSTIC_COLUMNS:
            if col_name not in existing_columns:
                await conn.execute(
                    f"ALTER TABLE transcript_segments ADD COLUMN {col_name} {col_type}"
                )

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def create_lecture(self, lecture: Lecture) -> Lecture:
        conn = self._require_conn()
        await conn.execute(
            """
            INSERT INTO lectures (
                id, original_filename, stored_filename, storage_path, content_type,
                extension, file_size_bytes, duration_seconds, status, error_message,
                stt_provider, transcription_model, language, created_at, updated_at,
                transcription_started_at, transcription_completed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lecture.id,
                lecture.original_filename,
                lecture.stored_filename,
                lecture.storage_path,
                lecture.content_type,
                lecture.extension,
                lecture.file_size_bytes,
                lecture.duration_seconds,
                lecture.status.value,
                lecture.error_message,
                lecture.stt_provider,
                lecture.transcription_model,
                lecture.language,
                _dt_to_iso(lecture.created_at),
                _dt_to_iso(lecture.updated_at),
                _dt_to_iso(lecture.transcription_started_at),
                _dt_to_iso(lecture.transcription_completed_at),
            ),
        )
        await conn.commit()
        return lecture

    async def get_lecture(self, lecture_id: str) -> Lecture | None:
        conn = self._require_conn()
        async with conn.execute(
            "SELECT * FROM lectures WHERE id = ?",
            (lecture_id,),
        ) as cursor:
            row = await cursor.fetchone()
        return _row_to_lecture(row) if row is not None else None

    async def list_lectures(self) -> list[Lecture]:
        conn = self._require_conn()
        async with conn.execute("SELECT * FROM lectures ORDER BY created_at DESC") as cursor:
            rows = await cursor.fetchall()
        return [_row_to_lecture(row) for row in rows]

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
        conn = self._require_conn()
        now_iso = _dt_to_iso(datetime.now(tz=UTC))
        clauses = ["status = ?", "error_message = ?", "updated_at = ?"]
        params: list[object] = [status.value, error_message, now_iso]

        if update_provider_fields:
            clauses.extend(["stt_provider = ?", "transcription_model = ?", "language = ?"])
            params.extend([stt_provider, transcription_model, language])

        if update_timestamps:
            clauses.extend(["transcription_started_at = ?", "transcription_completed_at = ?"])
            params.extend(
                [
                    _dt_to_iso(transcription_started_at),
                    _dt_to_iso(transcription_completed_at),
                ]
            )

        params.append(lecture_id)
        await conn.execute(
            f"UPDATE lectures SET {', '.join(clauses)} WHERE id = ?",
            params,
        )
        await conn.commit()
        return await self.get_lecture(lecture_id)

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
        conn = self._require_conn()
        now_iso = _dt_to_iso(completed_at)
        try:
            async with conn.execute("SELECT 1 FROM lectures WHERE id = ?", (lecture_id,)) as cur:
                if await cur.fetchone() is None:
                    await conn.rollback()
                    return None

            await conn.execute(
                "DELETE FROM transcript_segments WHERE lecture_id = ?",
                (lecture_id,),
            )
            if segments:
                await conn.executemany(
                    """
                    INSERT INTO transcript_segments (
                        id, lecture_id, segment_index, start_time, end_time, text, speaker,
                        avg_logprob, no_speech_prob, compression_ratio
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            seg.id,
                            lecture_id,
                            seg.segment_index,
                            seg.start_time,
                            seg.end_time,
                            seg.text,
                            seg.speaker,
                            seg.avg_logprob,
                            seg.no_speech_prob,
                            seg.compression_ratio,
                        )
                        for seg in segments
                    ],
                )
            await conn.execute(
                """
                UPDATE lectures
                SET status = ?,
                    error_message = NULL,
                    stt_provider = ?,
                    transcription_model = ?,
                    language = ?,
                    transcription_completed_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    LectureStatus.COMPLETED.value,
                    stt_provider,
                    transcription_model,
                    language,
                    now_iso,
                    now_iso,
                    lecture_id,
                ),
            )
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise
        return await self.get_lecture(lecture_id)

    async def get_transcript_segments(self, lecture_id: str) -> list[TranscriptSegment]:
        conn = self._require_conn()
        async with conn.execute(
            """
            SELECT * FROM transcript_segments
            WHERE lecture_id = ?
            ORDER BY segment_index ASC
            """,
            (lecture_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        return [_row_to_segment(row) for row in rows]

    async def create_analysis(self, analysis: LectureAnalysis) -> LectureAnalysis:
        conn = self._require_conn()
        await conn.execute(
            """
            INSERT INTO lecture_analyses (
                id, lecture_id, schema_version, prompt_version, llm_provider, llm_model,
                transcript_sha256, source_segment_count, created_at, content_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis.id,
                analysis.lecture_id,
                analysis.schema_version,
                analysis.prompt_version,
                analysis.llm_provider,
                analysis.llm_model,
                analysis.transcript_sha256,
                analysis.source_segment_count,
                _dt_to_iso(analysis.created_at),
                analysis.content_json,
            ),
        )
        await conn.commit()
        return analysis

    async def get_latest_analysis(self, lecture_id: str) -> LectureAnalysis | None:
        conn = self._require_conn()
        async with conn.execute(
            """
            SELECT * FROM lecture_analyses
            WHERE lecture_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (lecture_id,),
        ) as cursor:
            row = await cursor.fetchone()
        return _row_to_analysis(row) if row is not None else None

    async def list_analyses(self, lecture_id: str) -> list[LectureAnalysis]:
        conn = self._require_conn()
        async with conn.execute(
            """
            SELECT * FROM lecture_analyses
            WHERE lecture_id = ?
            ORDER BY created_at DESC, id DESC
            """,
            (lecture_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        return [_row_to_analysis(row) for row in rows]

    async def get_analysis(self, lecture_id: str, analysis_id: str) -> LectureAnalysis | None:
        conn = self._require_conn()
        async with conn.execute(
            """
            SELECT * FROM lecture_analyses
            WHERE lecture_id = ? AND id = ?
            """,
            (lecture_id, analysis_id),
        ) as cursor:
            row = await cursor.fetchone()
        return _row_to_analysis(row) if row is not None else None

    async def delete_lecture(self, lecture_id: str) -> bool:
        conn = self._require_conn()
        cursor = await conn.execute("DELETE FROM lectures WHERE id = ?", (lecture_id,))
        await conn.commit()
        return (cursor.rowcount or 0) > 0

    async def fail_in_flight_jobs(self, message: str) -> int:
        conn = self._require_conn()
        now_iso = _dt_to_iso(datetime.now(tz=UTC))
        cursor = await conn.execute(
            """
            UPDATE lectures
            SET status = ?, error_message = ?, updated_at = ?
            WHERE status IN (?, ?)
            """,
            (
                LectureStatus.FAILED.value,
                message,
                now_iso,
                LectureStatus.QUEUED.value,
                LectureStatus.PROCESSING.value,
            ),
        )
        await conn.commit()
        return cursor.rowcount or 0
