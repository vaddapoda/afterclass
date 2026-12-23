"""Audio validation, safe filename handling, and metadata probing utilities."""

import asyncio
import json
import logging
import os
import re
import shutil
from http import HTTPStatus
from pathlib import Path

from app.core.errors import AppError

logger = logging.getLogger(__name__)

# Canonical MIME types accepted per supported audio extension.
ALLOWED_MIME_TYPES_BY_EXT: dict[str, frozenset[str]] = {
    "mp3": frozenset({"audio/mpeg", "audio/mp3", "audio/x-mpeg", "application/octet-stream"}),
    "wav": frozenset(
        {"audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave", "application/octet-stream"}
    ),
    "m4a": frozenset(
        {"audio/mp4", "audio/x-m4a", "audio/m4a", "video/mp4", "application/octet-stream"}
    ),
    "webm": frozenset({"audio/webm", "video/webm", "application/octet-stream"}),
}

CANONICAL_MIME_BY_EXT: dict[str, str] = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "m4a": "audio/mp4",
    "webm": "audio/webm",
}

_HOMEBREW_BIN = Path("/opt/homebrew/bin")
_CONTROL_AND_UNSAFE_RE = re.compile(r"[\x00-\x1f\x7f<>:\"/\\|?*]+")
_WHITESPACE_RE = re.compile(r"\s+")


def sanitize_display_filename(raw_filename: str | None) -> str:
    """Strip directory components and unsafe characters for display metadata only.

    The returned string is NEVER used as a filesystem path; server-side storage
    always uses ``<lecture_id>.<ext>``.
    """
    if not raw_filename:
        return "untitled-lecture"
    # Handle both POSIX and Windows separators explicitly.
    basename = raw_filename.replace("\\", "/").rsplit("/", maxsplit=1)[-1].strip()
    cleaned = _CONTROL_AND_UNSAFE_RE.sub("_", basename)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip(" .")
    if not cleaned:
        return "untitled-lecture"
    return cleaned[:200]


def validate_audio_upload_metadata(
    *,
    filename: str | None,
    content_type: str | None,
    allowed_extensions: list[str],
) -> tuple[str, str, str]:
    """Validate uploaded filename extension and MIME type.

    Returns ``(sanitized_display_name, normalized_extension, canonical_content_type)``.
    Raises ``AppError`` (400 / 415) on invalid input.
    """
    display_name = sanitize_display_filename(filename)
    if "." not in display_name:
        raise AppError(
            "Uploaded file must have a supported audio extension.",
            status_code=HTTPStatus.BAD_REQUEST,
            code="missing_file_extension",
        )

    extension = display_name.rsplit(".", maxsplit=1)[-1].lower().strip()
    allowed_set = {ext.lower().lstrip(".") for ext in allowed_extensions}
    if extension not in allowed_set:
        supported = ", ".join(sorted(ext.upper() for ext in allowed_set))
        raise AppError(
            f"Unsupported audio format '.{extension}'. Supported formats: {supported}.",
            status_code=HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            code="unsupported_audio_format",
            details={"extension": extension, "supported_extensions": sorted(allowed_set)},
        )

    normalized_mime = (content_type or "application/octet-stream").split(";", maxsplit=1)[0]
    normalized_mime = normalized_mime.strip().lower()
    accepted_mimes = ALLOWED_MIME_TYPES_BY_EXT.get(
        extension,
        frozenset({"application/octet-stream"}),
    )
    if normalized_mime and normalized_mime not in accepted_mimes:
        raise AppError(
            f"Unsupported content type '{normalized_mime}' for '.{extension}' file.",
            status_code=HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            code="unsupported_content_type",
            details={"extension": extension, "content_type": normalized_mime},
        )

    canonical_mime = (
        CANONICAL_MIME_BY_EXT.get(extension, normalized_mime)
        if normalized_mime == "application/octet-stream"
        else normalized_mime
    )
    return display_name, extension, canonical_mime


def resolve_executable(name: str, configured_path: str | None = None) -> str | None:
    """Locate an executable by explicit path, PATH lookup, or Homebrew fallback."""
    if configured_path:
        candidate = Path(configured_path)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
        found = shutil.which(configured_path)
        return found

    found = shutil.which(name)
    if found:
        return found

    homebrew_candidate = _HOMEBREW_BIN / name
    if homebrew_candidate.is_file() and os.access(homebrew_candidate, os.X_OK):
        return str(homebrew_candidate)
    return None


def build_subprocess_env_with_ffmpeg(ffmpeg_executable: str | None) -> dict[str, str]:
    """Return a copy of os.environ ensuring ffmpeg's directory is on PATH."""
    env = os.environ.copy()
    if ffmpeg_executable:
        ffmpeg_dir = str(Path(ffmpeg_executable).resolve().parent)
        current_path = env.get("PATH", "")
        parts = current_path.split(os.pathsep) if current_path else []
        if ffmpeg_dir not in parts:
            env["PATH"] = f"{ffmpeg_dir}{os.pathsep}{current_path}" if current_path else ffmpeg_dir
    return env


async def probe_audio_duration(
    file_path: Path,
    *,
    ffprobe_path: str | None = None,
    timeout_seconds: float = 10.0,
) -> float | None:
    """Extract audio duration in seconds via ffprobe, returning None if unavailable."""
    executable = resolve_executable("ffprobe", ffprobe_path)
    if executable is None:
        logger.debug("ffprobe not found; skipping duration probe for %s", file_path.name)
        return None

    try:
        proc = await asyncio.create_subprocess_exec(
            executable,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(file_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_seconds)
    except TimeoutError:
        logger.warning("ffprobe timed out for %s", file_path.name)
        return None
    except OSError as exc:
        logger.warning("Failed to run ffprobe for %s: %s", file_path.name, exc)
        return None

    if proc.returncode != 0:
        logger.debug(
            "ffprobe returned %s for %s: %s",
            proc.returncode,
            file_path.name,
            stderr.decode(errors="replace").strip(),
        )
        return None

    try:
        payload = json.loads(stdout.decode())
        raw_duration = payload.get("format", {}).get("duration")
        if raw_duration is None:
            return None
        duration = float(raw_duration)
        return round(duration, 2) if duration >= 0 else None
    except (ValueError, TypeError, json.JSONDecodeError):
        return None
