"""End-to-end API tests for lecture upload, job lifecycle, transcript, and deletion."""

import asyncio
import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.lecture import Lecture, LectureStatus
from app.repositories.sqlite import SQLiteLectureRepository
from app.services.transcription.base import TranscriptionError, TranscriptionSegment
from tests.conftest import FakeTranscriptionProvider


def _wait_for_jobs(client: TestClient) -> None:
    runner = client.app.state.job_runner  # type: ignore[attr-defined]
    client.portal.call(runner.wait_until_idle)  # type: ignore[attr-defined]


def test_full_lecture_lifecycle_with_mocked_stt(
    client: TestClient,
    test_settings: Settings,
    fake_provider: FakeTranscriptionProvider,
) -> None:
    # 1. Empty list initially
    res_list = client.get("/api/v1/lectures")
    assert res_list.status_code == 200
    assert res_list.json() == {"lectures": [], "total": 0}

    # 2. Upload valid audio file (with traversal attempt in original filename)
    audio_bytes = b"RIFF" + (b"\x00" * 1024)
    res_upload = client.post(
        "/api/v1/lectures",
        files={"file": ("../../Week 1/Intro Lecture.wav", audio_bytes, "audio/wav")},
    )
    assert res_upload.status_code == 201
    lecture = res_upload.json()
    lecture_id = lecture["id"]
    assert lecture["original_filename"] == "Intro Lecture.wav"
    assert lecture["extension"] == "wav"
    assert lecture["file_size_bytes"] == len(audio_bytes)
    assert lecture["status"] == "uploaded"

    # Stored file must exist strictly inside audio dir under server-generated ID.
    stored_file = test_settings.resolved_audio_storage_dir / f"{lecture_id}.wav"
    assert stored_file.is_file()

    # 3. Transcript is not ready before transcription completes
    res_not_ready = client.get(f"/api/v1/lectures/{lecture_id}/transcript")
    assert res_not_ready.status_code == 409
    assert res_not_ready.json()["error"]["code"] == "transcript_not_ready"

    # 4. Trigger background transcription
    res_start = client.post(f"/api/v1/lectures/{lecture_id}/transcribe")
    assert res_start.status_code == 202
    assert res_start.json()["lecture"]["status"] == "queued"

    _wait_for_jobs(client)

    # 5. Verify completed lecture metadata & transcript ordering
    res_get = client.get(f"/api/v1/lectures/{lecture_id}")
    assert res_get.status_code == 200
    completed = res_get.json()
    assert completed["status"] == "completed"
    assert completed["stt_provider"] == "fake_whisper"
    assert completed["transcription_model"] == "fake-tiny"
    assert completed["transcription_started_at"] is not None
    assert completed["transcription_completed_at"] is not None

    res_transcript = client.get(f"/api/v1/lectures/{lecture_id}/transcript")
    assert res_transcript.status_code == 200
    transcript = res_transcript.json()
    assert transcript["lecture_id"] == lecture_id
    assert transcript["language"] == "en"
    assert [s["segment_index"] for s in transcript["segments"]] == [0, 1]
    assert transcript["segments"][0]["start_time"] == 0.0
    assert transcript["segments"][0]["text"] == "Welcome to Afterclass."
    assert transcript["segments"][0]["speaker"] is None
    assert "modular monolith architecture" in transcript["full_text"]
    assert len(fake_provider.calls) == 1

    # 6. Delete lecture removes DB record and local audio file
    res_delete = client.delete(f"/api/v1/lectures/{lecture_id}")
    assert res_delete.status_code == 200
    assert res_delete.json() == {"deleted": True, "lecture_id": lecture_id}
    assert not stored_file.exists()
    assert client.get(f"/api/v1/lectures/{lecture_id}").status_code == 404


def test_upload_validation_rejects_bad_format_and_oversized_file(client: TestClient) -> None:
    res_bad = client.post(
        "/api/v1/lectures",
        files={"file": ("slides.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert res_bad.status_code == 415
    assert res_bad.json()["error"]["code"] == "unsupported_audio_format"

    # test_settings caps upload size at 1 MB.
    oversized = b"a" * (1024 * 1024 + 128)
    res_big = client.post(
        "/api/v1/lectures",
        files={"file": ("huge.mp3", oversized, "audio/mpeg")},
    )
    assert res_big.status_code == 413
    assert res_big.json()["error"]["code"] == "file_too_large"


def test_failed_transcription_can_be_retried_successfully(
    test_settings: Settings,
) -> None:
    provider = FakeTranscriptionProvider(
        fail_with=TranscriptionError("Model not cached locally.", code="model_not_cached")
    )
    app = create_app(settings=test_settings, transcription_provider=provider)

    with TestClient(app) as client:
        res_upload = client.post(
            "/api/v1/lectures?auto_transcribe=true",
            files={"file": ("demo.m4a", b"fake-audio-bytes", "audio/mp4")},
        )
        assert res_upload.status_code == 201
        lecture_id = res_upload.json()["id"]
        assert res_upload.json()["status"] == "queued"

        _wait_for_jobs(client)

        failed = client.get(f"/api/v1/lectures/{lecture_id}").json()
        assert failed["status"] == "failed"
        assert "Model not cached locally." in failed["error_message"]

        # Retry after resolving the error.
        provider.fail_with = None
        res_retry = client.post(f"/api/v1/lectures/{lecture_id}/transcribe")
        assert res_retry.status_code == 202

        _wait_for_jobs(client)

        retried = client.get(f"/api/v1/lectures/{lecture_id}").json()
        assert retried["status"] == "completed"
        assert retried["error_message"] is None


def test_startup_recovers_in_flight_jobs_as_failed(
    test_settings: Settings,
    fake_provider: FakeTranscriptionProvider,
) -> None:
    db_path: Path = test_settings.resolved_database_path

    async def seed_interrupted() -> None:
        repo = SQLiteLectureRepository(db_path)
        await repo.initialize()
        now = datetime.now(tz=UTC)
        await repo.create_lecture(
            Lecture(
                id="lec_interrupted_1",
                original_filename="lecture.wav",
                stored_filename="lec_interrupted_1.wav",
                storage_path=str(
                    test_settings.resolved_audio_storage_dir / "lec_interrupted_1.wav"
                ),
                content_type="audio/wav",
                extension="wav",
                file_size_bytes=123,
                duration_seconds=None,
                status=LectureStatus.PROCESSING,
                error_message=None,
                stt_provider="mlx_whisper",
                transcription_model="fake-tiny",
                language=None,
                created_at=now,
                updated_at=now,
            )
        )
        await repo.close()

    asyncio.run(seed_interrupted())

    app = create_app(settings=test_settings, transcription_provider=fake_provider)
    with TestClient(app) as client:
        recovered = client.get("/api/v1/lectures/lec_interrupted_1").json()
        assert recovered["status"] == "failed"
        assert "restart" in recovered["error_message"].lower()


def test_delete_blocks_actively_processing_lecture(
    client: TestClient,
    test_settings: Settings,
) -> None:
    repo: SQLiteLectureRepository = client.app.state.lecture_repository  # type: ignore[attr-defined]
    now = datetime.now(tz=UTC)

    async def seed_processing() -> None:
        await repo.create_lecture(
            Lecture(
                id="lec_processing_1",
                original_filename="busy.mp3",
                stored_filename="lec_processing_1.mp3",
                storage_path=str(test_settings.resolved_audio_storage_dir / "lec_processing_1.mp3"),
                content_type="audio/mpeg",
                extension="mp3",
                file_size_bytes=512,
                duration_seconds=None,
                status=LectureStatus.PROCESSING,
                error_message=None,
                stt_provider="mlx_whisper",
                transcription_model="fake-tiny",
                language=None,
                created_at=now,
                updated_at=now,
            )
        )

    client.portal.call(seed_processing)  # type: ignore[attr-defined]
    res = client.delete("/api/v1/lectures/lec_processing_1")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "lecture_processing"


def test_diagnostics_persisted_and_structured_metrics_logged_without_breaking_api(
    test_settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = FakeTranscriptionProvider(
        segments=[
            TranscriptionSegment(
                start_time=0.0,
                end_time=4.0,
                text="Diagnostic segment.",
                avg_logprob=-0.18,
                no_speech_prob=0.02,
                compression_ratio=1.24,
            )
        ]
    )
    app = create_app(settings=test_settings, transcription_provider=provider)
    root_logger = logging.getLogger()
    root_logger.addHandler(caplog.handler)
    try:
        with (
            caplog.at_level(logging.INFO, logger="app.services.lectures"),
            TestClient(app) as client,
        ):
            res_upload = client.post(
                "/api/v1/lectures?auto_transcribe=true",
                files={"file": ("diag.wav", b"RIFF0000", "audio/wav")},
            )
            lecture_id = res_upload.json()["id"]
            _wait_for_jobs(client)

            # Public transcript API contract remains unchanged (no internal diagnostics/paths).
            api_segment = client.get(f"/api/v1/lectures/{lecture_id}/transcript").json()[
                "segments"
            ][0]
            assert set(api_segment.keys()) == {
                "id",
                "segment_index",
                "start_time",
                "end_time",
                "text",
                "speaker",
            }

            # Raw decoder diagnostics are persisted in SQLite for future analysis.
            repo: SQLiteLectureRepository = client.app.state.lecture_repository  # type: ignore[attr-defined]
            stored_segments = client.portal.call(repo.get_transcript_segments, lecture_id)  # type: ignore[attr-defined]
            assert len(stored_segments) == 1
            assert stored_segments[0].avg_logprob == -0.18
            assert stored_segments[0].no_speech_prob == 0.02
            assert stored_segments[0].compression_ratio == 1.24
    finally:
        root_logger.removeHandler(caplog.handler)

    completion_records = [
        record
        for record in caplog.records
        if "Completed transcription for lecture" in record.getMessage()
    ]
    assert len(completion_records) == 1
    rec = completion_records[0]
    assert rec.lecture_id == lecture_id  # type: ignore[attr-defined]
    assert rec.model == "fake-tiny"  # type: ignore[attr-defined]
    assert rec.inference_seconds == 0.125  # type: ignore[attr-defined]
    assert rec.model_cache_hit is True  # type: ignore[attr-defined]
    assert rec.total_job_seconds >= 0.0  # type: ignore[attr-defined]
    assert hasattr(rec, "rtf")


async def test_sqlite_migrates_legacy_segments_table_without_diagnostic_columns(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE lectures (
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
        CREATE TABLE transcript_segments (
            id TEXT PRIMARY KEY,
            lecture_id TEXT NOT NULL,
            segment_index INTEGER NOT NULL,
            start_time REAL NOT NULL,
            end_time REAL NOT NULL,
            text TEXT NOT NULL,
            speaker TEXT,
            FOREIGN KEY (lecture_id) REFERENCES lectures (id) ON DELETE CASCADE,
            UNIQUE (lecture_id, segment_index)
        );
        """
    )
    conn.close()

    repo = SQLiteLectureRepository(db_path)
    await repo.initialize()
    await repo.close()

    check_conn = sqlite3.connect(db_path)
    columns = {row[1] for row in check_conn.execute("PRAGMA table_info(transcript_segments)")}
    check_conn.close()
    assert {"avg_logprob", "no_speech_prob", "compression_ratio"}.issubset(columns)
