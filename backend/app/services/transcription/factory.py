"""Factory for constructing the configured TranscriptionProvider."""

from app.core.config import Settings
from app.services.transcription.base import TranscriptionProvider
from app.services.transcription.mlx_whisper_provider import MLXWhisperProvider


def build_transcription_provider(settings: Settings) -> TranscriptionProvider:
    """Create the speech-to-text provider defined by application settings."""
    if settings.stt_provider == "mlx_whisper":
        return MLXWhisperProvider(
            model_name=settings.whisper_model,
            allow_model_download=settings.whisper_allow_model_download,
            ffmpeg_path=settings.ffmpeg_path,
            initial_prompt=settings.whisper_initial_prompt,
        )
    raise ValueError(f"Unsupported STT provider: {settings.stt_provider!r}")
