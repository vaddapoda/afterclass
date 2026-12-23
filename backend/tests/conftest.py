"""Shared pytest fixtures for backend API tests."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.llm.base import LLMResponse
from app.services.transcription.base import (
    TranscriptionError,
    TranscriptionMetrics,
    TranscriptionResult,
    TranscriptionSegment,
)


class FakeTranscriptionProvider:
    """Deterministic in-memory TranscriptionProvider for automated tests."""

    def __init__(
        self,
        *,
        provider_name: str = "fake_whisper",
        model_name: str = "fake-tiny",
        segments: list[TranscriptionSegment] | None = None,
        language: str | None = "en",
        fail_with: TranscriptionError | None = None,
    ) -> None:
        self._provider_name = provider_name
        self._model_name = model_name
        self.segments = (
            segments
            if segments is not None
            else [
                TranscriptionSegment(start_time=0.0, end_time=3.5, text="Welcome to Afterclass."),
                TranscriptionSegment(
                    start_time=3.5,
                    end_time=8.2,
                    text="Today we cover modular monolith architecture.",
                ),
            ]
        )
        self.language = language
        self.fail_with = fail_with
        self.calls: list[tuple[Path, str | None]] = []

    @property
    def provider_name(self) -> str:
        return self._provider_name

    @property
    def model_name(self) -> str:
        return self._model_name

    def transcribe(
        self,
        audio_path: Path,
        *,
        language: str | None = None,
    ) -> TranscriptionResult:
        self.calls.append((audio_path, language))
        if self.fail_with is not None:
            raise self.fail_with
        return TranscriptionResult(
            provider=self._provider_name,
            model=self._model_name,
            language=language or self.language,
            segments=list(self.segments),
            metrics=TranscriptionMetrics(
                model_load_seconds=0.0,
                model_cache_hit=True,
                inference_seconds=0.125,
            ),
        )


class FakeLLMProvider:
    """Deterministic in-memory LLMProvider for analysis API tests."""

    def __init__(self, content: str | None = None) -> None:
        self.content = content or (
            '{"overview":[{"text":"The lecture introduces modular monolith architecture.",'
            '"kind":"explicit_statement","sources":[{"segment_ids":["SOURCE_0"]}]}],'
            '"summary":[{"text":"The speaker says the architecture is covered today.",'
            '"kind":"explicit_statement","sources":[{"segment_ids":["SOURCE_1"]}]}],'
            '"topics":[{"title":"Modular monolith architecture",'
            '"sources":[{"segment_ids":["SOURCE_1"]}],"subtopics":[],'
            '"claims":[{"text":"It is the main subject of this lecture.",'
            '"kind":"explicit_statement","sources":[{"segment_ids":["SOURCE_1"]}]}]}],'
            '"key_explanations":[]}'
        )
        self.calls: list[tuple[str, str | None, float]] = []

    @property
    def provider_name(self) -> str:
        return "fake_llm"

    @property
    def model_name(self) -> str:
        return "fake-analysis-model"

    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> LLMResponse:
        self.calls.append((prompt, system_prompt, temperature))
        return LLMResponse(content=self.content, model=self.model_name)


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Return isolated test settings independent from any local .env or storage dir."""
    return Settings(
        _env_file=None,
        app_name="Afterclass Test API",
        app_version="0.1.0-test",
        app_env="test",
        debug=False,
        log_level="WARNING",
        log_format="console",
        cors_origins=["http://localhost:3000"],
        storage_dir=tmp_path / "storage",
        max_upload_size_mb=1,
        upload_chunk_size_bytes=65536,
    )


@pytest.fixture
def fake_provider() -> FakeTranscriptionProvider:
    return FakeTranscriptionProvider()


@pytest.fixture
def fake_llm_provider() -> FakeLLMProvider:
    return FakeLLMProvider()


@pytest.fixture
def client(
    test_settings: Settings,
    fake_provider: FakeTranscriptionProvider,
    fake_llm_provider: FakeLLMProvider,
) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient wired with isolated storage and fake STT."""
    app = create_app(
        settings=test_settings,
        transcription_provider=fake_provider,
        llm_provider=fake_llm_provider,
    )
    with TestClient(app) as test_client:
        yield test_client
