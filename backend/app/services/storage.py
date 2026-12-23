"""Local filesystem storage service for safely streaming and managing audio files."""

import logging
import re
from http import HTTPStatus
from pathlib import Path

import aiofiles
from fastapi import UploadFile

from app.core.errors import AppError

logger = logging.getLogger(__name__)

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")
_SAFE_EXT_RE = re.compile(r"^[a-z0-9]{1,10}$")


class AudioStorageService:
    """Stores uploaded lecture audio safely within a configured local directory."""

    def __init__(
        self,
        base_dir: Path,
        *,
        max_upload_size_bytes: int,
        chunk_size_bytes: int = 1024 * 1024,
    ) -> None:
        self._base_dir = base_dir.resolve()
        self._max_upload_size_bytes = max_upload_size_bytes
        self._chunk_size_bytes = chunk_size_bytes

    @property
    def base_dir(self) -> Path:
        return self._base_dir

    def ensure_base_dir(self) -> None:
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def build_safe_filename(self, lecture_id: str, extension: str) -> str:
        """Construct a deterministic, traversal-free server-side filename."""
        normalized_ext = extension.lower().lstrip(".")
        if not _SAFE_ID_RE.match(lecture_id):
            raise ValueError(f"Invalid lecture identifier format: {lecture_id!r}")
        if not _SAFE_EXT_RE.match(normalized_ext):
            raise ValueError(f"Invalid file extension format: {extension!r}")
        return f"{lecture_id}.{normalized_ext}"

    def resolve_safe_path(self, filename: str) -> Path:
        """Resolve a filename strictly inside ``base_dir``, rejecting path traversal."""
        if not filename or "/" in filename or "\\" in filename or filename in {".", ".."}:
            raise AppError(
                "Invalid storage filename.",
                status_code=HTTPStatus.BAD_REQUEST,
                code="invalid_storage_path",
            )
        candidate = (self._base_dir / filename).resolve()
        if candidate.parent != self._base_dir:
            raise AppError(
                "Resolved storage path escapes storage root.",
                status_code=HTTPStatus.BAD_REQUEST,
                code="invalid_storage_path",
            )
        return candidate

    async def save_upload(
        self,
        upload: UploadFile,
        *,
        lecture_id: str,
        extension: str,
    ) -> tuple[str, Path, int]:
        """Stream an uploaded file to disk in chunks, enforcing max size mid-stream.

        Returns ``(stored_filename, absolute_path, bytes_written)``.
        Removes any partial file if the upload is empty, exceeds the limit, or fails.
        """
        self.ensure_base_dir()
        stored_filename = self.build_safe_filename(lecture_id, extension)
        target_path = self.resolve_safe_path(stored_filename)
        total_bytes = 0

        try:
            async with aiofiles.open(target_path, "wb") as destination:
                while True:
                    chunk = await upload.read(self._chunk_size_bytes)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > self._max_upload_size_bytes:
                        raise AppError(
                            (
                                "Uploaded file exceeds maximum allowed size of "
                                f"{self._max_upload_size_bytes // (1024 * 1024)} MB."
                            ),
                            status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                            code="file_too_large",
                            details={"max_bytes": self._max_upload_size_bytes},
                        )
                    await destination.write(chunk)
        except Exception:
            self._unlink_quietly(target_path)
            raise

        if total_bytes == 0:
            self._unlink_quietly(target_path)
            raise AppError(
                "Uploaded audio file is empty.",
                status_code=HTTPStatus.BAD_REQUEST,
                code="empty_upload",
            )

        logger.info("Stored lecture audio %s (%d bytes)", stored_filename, total_bytes)
        return stored_filename, target_path, total_bytes

    def delete_file(self, stored_filename: str) -> bool:
        """Delete a stored audio file safely. Returns True if a file was removed."""
        path = self.resolve_safe_path(stored_filename)
        if not path.exists():
            return False
        path.unlink()
        logger.info("Deleted stored lecture audio %s", stored_filename)
        return True

    @staticmethod
    def _unlink_quietly(path: Path) -> None:
        try:
            if path.exists():
                path.unlink()
        except OSError as exc:
            logger.warning("Failed to remove partial upload %s: %s", path.name, exc)
