"""Tests for MLXWhisperProvider logic without downloading models or running Metal."""

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.core.config import Settings
from app.services.transcription.base import (
    TranscriptionError,
    compute_real_time_factor,
)
from app.services.transcription.factory import build_transcription_provider
from app.services.transcription.mlx_whisper_provider import MLXWhisperProvider


def test_provider_fails_cleanly_when_audio_file_missing(tmp_path: Path) -> None:
    provider = MLXWhisperProvider(model_name="mlx-community/whisper-tiny")

    with pytest.raises(TranscriptionError) as exc:
        provider.transcribe(tmp_path / "missing.wav")
    assert exc.value.code == "audio_file_missing"


def test_provider_refuses_download_when_model_not_cached(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audio_file = tmp_path / "sample.wav"
    audio_file.write_bytes(b"RIFF0000")

    fake_errors = types.SimpleNamespace(LocalEntryNotFoundError=FileNotFoundError)
    fake_hf = types.ModuleType("huggingface_hub")
    fake_hf_errors = types.ModuleType("huggingface_hub.errors")
    fake_hf_errors.LocalEntryNotFoundError = fake_errors.LocalEntryNotFoundError

    def raise_not_cached(**_: object) -> str:
        raise FileNotFoundError("not cached")

    fake_hf.snapshot_download = raise_not_cached
    monkeypatch.setitem(sys.modules, "huggingface_hub", fake_hf)
    monkeypatch.setitem(sys.modules, "huggingface_hub.errors", fake_hf_errors)
    monkeypatch.setattr(
        "app.services.transcription.mlx_whisper_provider.resolve_executable",
        lambda name, path=None: "/opt/homebrew/bin/ffmpeg",
    )

    provider = MLXWhisperProvider(
        model_name="mlx-community/whisper-large-v3-turbo",
        allow_model_download=False,
    )
    with pytest.raises(TranscriptionError) as exc:
        provider.transcribe(audio_file)

    assert exc.value.code == "model_not_cached"
    assert "WHISPER_ALLOW_MODEL_DOWNLOAD=true" in exc.value.message


def test_provider_caches_model_and_normalizes_ordered_segments(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audio_file = tmp_path / "sample.wav"
    audio_file.write_bytes(b"RIFF0000")
    local_model_dir = tmp_path / "local-whisper-model"
    local_model_dir.mkdir()

    get_model_mock = MagicMock()
    sync_mock = MagicMock()
    transcribe_mock = MagicMock(
        return_value={
            "language": "en",
            "segments": [
                {
                    "start": -0.5,
                    "end": 2.4,
                    "text": "  First segment.  ",
                    "avg_logprob": -0.25,
                    "no_speech_prob": 0.01,
                    "compression_ratio": 1.32,
                },
                {"start": 2.4, "end": 2.5, "text": "   "},
                {
                    "start": 4.0,
                    "end": 3.0,
                    "text": "Second segment.",
                    "avg_logprob": float("nan"),
                    "no_speech_prob": float("inf"),
                },
            ],
        }
    )

    fake_mlx_core = types.ModuleType("mlx.core")
    fake_mlx_core.float16 = "float16"
    fake_mlx_core.synchronize = sync_mock
    fake_mlx_pkg = types.ModuleType("mlx")
    fake_mlx_pkg.core = fake_mlx_core

    fake_model_holder = types.SimpleNamespace(get_model=get_model_mock)
    fake_mlx_transcribe = types.ModuleType("mlx_whisper.transcribe")
    fake_mlx_transcribe.ModelHolder = fake_model_holder

    fake_mlx_whisper = types.ModuleType("mlx_whisper")
    fake_mlx_whisper.transcribe = transcribe_mock

    monkeypatch.setitem(sys.modules, "mlx", fake_mlx_pkg)
    monkeypatch.setitem(sys.modules, "mlx.core", fake_mlx_core)
    monkeypatch.setitem(sys.modules, "mlx_whisper", fake_mlx_whisper)
    monkeypatch.setitem(sys.modules, "mlx_whisper.transcribe", fake_mlx_transcribe)
    monkeypatch.setattr(
        "app.services.transcription.mlx_whisper_provider.resolve_executable",
        lambda name, path=None: "/opt/homebrew/bin/ffmpeg",
    )

    provider = MLXWhisperProvider(model_name=str(local_model_dir), allow_model_download=False)

    first = provider.transcribe(audio_file, language="en")
    second = provider.transcribe(audio_file, language="en")

    # Model should be loaded only once and reused across calls.
    assert get_model_mock.call_count == 1
    assert transcribe_mock.call_count == 2
    # Synchronize called once for cold load + once per inference (total 3).
    assert sync_mock.call_count == 3

    # initial_prompt must NOT be forwarded when unconfigured.
    assert "initial_prompt" not in transcribe_mock.call_args_list[0].kwargs

    assert first.metrics is not None
    assert first.metrics.model_cache_hit is False
    assert first.metrics.model_load_seconds >= 0.0
    assert first.metrics.inference_seconds >= 0.0

    assert second.metrics is not None
    assert second.metrics.model_cache_hit is True
    assert second.metrics.model_load_seconds == 0.0
    assert second.metrics.inference_seconds >= 0.0

    assert first.provider == "mlx_whisper"
    assert first.language == "en"
    assert len(first.segments) == 2
    assert first.segments[0].start_time == 0.0
    assert first.segments[0].end_time == 2.4
    assert first.segments[0].text == "First segment."
    assert first.segments[0].avg_logprob == -0.25
    assert first.segments[0].no_speech_prob == 0.01
    assert first.segments[0].compression_ratio == 1.32
    assert first.segments[1].start_time == 4.0
    assert first.segments[1].end_time == 4.0
    assert first.segments[1].text == "Second segment."
    assert first.segments[1].avg_logprob is None
    assert first.segments[1].no_speech_prob is None
    assert first.segments[1].compression_ratio is None
    assert first.segments[0].speaker is None
    assert second.segments == first.segments


def test_provider_forwards_initial_prompt_from_settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audio_file = tmp_path / "sample.wav"
    audio_file.write_bytes(b"RIFF0000")
    local_model_dir = tmp_path / "local-whisper-model"
    local_model_dir.mkdir()

    transcribe_mock = MagicMock(return_value={"language": "en", "segments": []})
    fake_mlx_core = types.ModuleType("mlx.core")
    fake_mlx_core.float16 = "float16"
    fake_mlx_core.synchronize = MagicMock()
    fake_mlx_pkg = types.ModuleType("mlx")
    fake_mlx_pkg.core = fake_mlx_core

    fake_mlx_transcribe = types.ModuleType("mlx_whisper.transcribe")
    fake_mlx_transcribe.ModelHolder = types.SimpleNamespace(get_model=MagicMock())
    fake_mlx_whisper = types.ModuleType("mlx_whisper")
    fake_mlx_whisper.transcribe = transcribe_mock

    monkeypatch.setitem(sys.modules, "mlx", fake_mlx_pkg)
    monkeypatch.setitem(sys.modules, "mlx.core", fake_mlx_core)
    monkeypatch.setitem(sys.modules, "mlx_whisper", fake_mlx_whisper)
    monkeypatch.setitem(sys.modules, "mlx_whisper.transcribe", fake_mlx_transcribe)
    monkeypatch.setattr(
        "app.services.transcription.mlx_whisper_provider.resolve_executable",
        lambda name, path=None: "/opt/homebrew/bin/ffmpeg",
    )

    settings = Settings(
        _env_file=None,
        whisper_model=str(local_model_dir),
        whisper_language="en",
        whisper_initial_prompt="Course glossary: Fourier transform, Nyquist.",
    )
    provider = build_transcription_provider(settings)
    provider.transcribe(audio_file, language=settings.whisper_language)

    call_kwargs = transcribe_mock.call_args.kwargs
    assert call_kwargs["language"] == "en"
    assert call_kwargs["initial_prompt"] == "Course glossary: Fourier transform, Nyquist."


def test_compute_real_time_factor_guards_zero_and_missing_duration() -> None:
    assert compute_real_time_factor(2.5, 50.0) == 0.05
    assert compute_real_time_factor(1.23456, 3.0) == 0.4115
    assert compute_real_time_factor(1.0, 0.0) is None
    assert compute_real_time_factor(1.0, -5.0) is None
    assert compute_real_time_factor(1.0, None) is None
