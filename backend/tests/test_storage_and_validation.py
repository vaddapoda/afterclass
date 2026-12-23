"""Tests for audio upload validation, filename sanitization, and storage safety."""

import io
from pathlib import Path

import pytest
from fastapi import UploadFile

from app.core.errors import AppError
from app.processors.audio import sanitize_display_filename, validate_audio_upload_metadata
from app.services.storage import AudioStorageService


def test_sanitize_display_filename_strips_traversal_and_unsafe_chars() -> None:
    assert sanitize_display_filename("../../etc/passwd.mp3") == "passwd.mp3"
    assert sanitize_display_filename(r"C:\lectures\CS101: Intro?.wav") == "CS101_ Intro_.wav"
    assert sanitize_display_filename("") == "untitled-lecture"
    assert sanitize_display_filename("   ...  ") == "untitled-lecture"


def test_validate_audio_upload_metadata_accepts_supported_formats() -> None:
    name, ext, mime = validate_audio_upload_metadata(
        filename="Lecture 01.M4A",
        content_type="audio/x-m4a",
        allowed_extensions=["mp3", "wav", "m4a", "webm"],
    )
    assert name == "Lecture 01.M4A"
    assert ext == "m4a"
    assert mime == "audio/x-m4a"

    # Generic octet-stream falls back to canonical MIME for supported extension.
    _, ext_webm, mime_webm = validate_audio_upload_metadata(
        filename="recording.webm",
        content_type="application/octet-stream",
        allowed_extensions=["mp3", "wav", "m4a", "webm"],
    )
    assert ext_webm == "webm"
    assert mime_webm == "audio/webm"


def test_validate_audio_upload_metadata_rejects_invalid_inputs() -> None:
    with pytest.raises(AppError) as missing_ext:
        validate_audio_upload_metadata(
            filename="noextension",
            content_type="audio/mpeg",
            allowed_extensions=["mp3"],
        )
    assert missing_ext.value.code == "missing_file_extension"

    with pytest.raises(AppError) as bad_ext:
        validate_audio_upload_metadata(
            filename="notes.pdf",
            content_type="application/pdf",
            allowed_extensions=["mp3", "wav"],
        )
    assert bad_ext.value.code == "unsupported_audio_format"

    with pytest.raises(AppError) as bad_mime:
        validate_audio_upload_metadata(
            filename="evil.mp3",
            content_type="text/html",
            allowed_extensions=["mp3", "wav"],
        )
    assert bad_mime.value.code == "unsupported_content_type"


async def test_storage_streams_saves_and_deletes_safely(tmp_path: Path) -> None:
    storage = AudioStorageService(
        tmp_path / "audio",
        max_upload_size_bytes=200_000,
        chunk_size_bytes=65536,
    )
    payload = b"RIFF" + (b"\x00" * 100_000)
    upload = UploadFile(filename="lecture.wav", file=io.BytesIO(payload))

    stored_name, saved_path, size = await storage.save_upload(
        upload,
        lecture_id="lec_12345678",
        extension="wav",
    )

    assert stored_name == "lec_12345678.wav"
    assert saved_path.parent == storage.base_dir
    assert size == len(payload)
    assert saved_path.read_bytes() == payload

    assert storage.delete_file(stored_name) is True
    assert not saved_path.exists()
    assert storage.delete_file(stored_name) is False


async def test_storage_rejects_oversized_and_empty_uploads_without_leftovers(
    tmp_path: Path,
) -> None:
    storage = AudioStorageService(
        tmp_path / "audio",
        max_upload_size_bytes=1024,
        chunk_size_bytes=512,
    )

    empty_upload = UploadFile(filename="empty.mp3", file=io.BytesIO(b""))
    with pytest.raises(AppError) as empty_exc:
        await storage.save_upload(empty_upload, lecture_id="lec_empty_01", extension="mp3")
    assert empty_exc.value.code == "empty_upload"
    assert list(storage.base_dir.iterdir()) == []

    big_upload = UploadFile(filename="big.mp3", file=io.BytesIO(b"x" * 2048))
    with pytest.raises(AppError) as big_exc:
        await storage.save_upload(big_upload, lecture_id="lec_big_0001", extension="mp3")
    assert big_exc.value.code == "file_too_large"
    assert big_exc.value.status_code == 413
    assert list(storage.base_dir.iterdir()) == []


def test_storage_blocks_path_traversal(tmp_path: Path) -> None:
    storage = AudioStorageService(tmp_path / "audio", max_upload_size_bytes=1024)

    for bad_name in ("../secret.txt", "nested/file.mp3", "..\\windows.wav", "..", ""):
        with pytest.raises(AppError) as exc:
            storage.resolve_safe_path(bad_name)
        assert exc.value.code == "invalid_storage_path"
