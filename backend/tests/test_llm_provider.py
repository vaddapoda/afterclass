import httpx
import pytest

from app.core.config import Settings
from app.services.llm.base import LLMError
from app.services.llm.factory import build_llm_provider
from app.services.llm.ollama_provider import OllamaProvider


class FakeResponse:
    def __init__(self, data, status_error=None):
        self.data = data
        self.status_error = status_error

    def raise_for_status(self):
        if self.status_error:
            raise self.status_error

    def json(self):
        return self.data


class FakeClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.request_url = None
        self.request_payload = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, json):
        self.request_url = url
        self.request_payload = json

        if self.error:
            raise self.error

        return self.response


@pytest.mark.asyncio
async def test_ollama_success(monkeypatch):
    fake = FakeClient(
        response=FakeResponse(
            {
                "model": "mimo-v2.6:latest",
                "message": {"content": "RAM stores active data."},
                "prompt_eval_count": 20,
                "eval_count": 10,
            }
        )
    )

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: fake,
    )

    provider = OllamaProvider(
        base_url="http://localhost:11434/",
        model="mimo-v2.6:latest",
    )

    result = await provider.generate(
        prompt="Explain RAM.",
        system_prompt="Be concise.",
    )

    assert result.content == "RAM stores active data."
    assert result.model == "mimo-v2.6:latest"
    assert result.input_tokens == 20
    assert result.output_tokens == 10

    assert fake.request_url == "http://localhost:11434/api/chat"
    assert fake.request_payload["stream"] is False
    assert fake.request_payload["think"] is False
    assert fake.request_payload["messages"][0]["role"] == "system"


@pytest.mark.asyncio
async def test_ollama_without_system_prompt(monkeypatch):
    fake = FakeClient(
        response=FakeResponse(
            {
                "model": "mimo-v2.6:latest",
                "message": {"content": "A response."},
            }
        )
    )

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: fake)

    provider = OllamaProvider(
        base_url="http://localhost:11434",
        model="mimo-v2.6:latest",
    )

    result = await provider.generate("Hello")

    assert result.content == "A response."
    assert len(fake.request_payload["messages"]) == 1
    assert fake.request_payload["messages"][0]["role"] == "user"


@pytest.mark.asyncio
async def test_ollama_timeout(monkeypatch):
    fake = FakeClient(error=httpx.TimeoutException("Timed out"))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: fake)

    provider = OllamaProvider("http://localhost:11434", "mimo-v2.6:latest")

    with pytest.raises(LLMError) as exc:
        await provider.generate("Hello")

    assert exc.value.code == "llm_timeout"


@pytest.mark.asyncio
async def test_ollama_connection_error(monkeypatch):
    fake = FakeClient(error=httpx.ConnectError("Connection refused"))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: fake)

    provider = OllamaProvider("http://localhost:11434", "mimo-v2.6:latest")

    with pytest.raises(LLMError) as exc:
        await provider.generate("Hello")

    assert exc.value.code == "llm_connection_error"


@pytest.mark.asyncio
async def test_ollama_http_error(monkeypatch):
    request = httpx.Request("POST", "http://localhost:11434/api/chat")
    response = httpx.Response(500, request=request)

    fake = FakeClient(
        response=FakeResponse(
            {},
            status_error=httpx.HTTPStatusError(
                "Server error",
                request=request,
                response=response,
            ),
        )
    )

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: fake)

    provider = OllamaProvider("http://localhost:11434", "mimo-v2.6:latest")

    with pytest.raises(LLMError) as exc:
        await provider.generate("Hello")

    assert exc.value.code == "llm_http_error"


@pytest.mark.asyncio
async def test_ollama_empty_response(monkeypatch):
    fake = FakeClient(
        response=FakeResponse(
            {
                "model": "mimo-v2.6:latest",
                "message": {"content": ""},
            }
        )
    )

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: fake)

    provider = OllamaProvider("http://localhost:11434", "mimo-v2.6:latest")

    with pytest.raises(LLMError) as exc:
        await provider.generate("Hello")

    assert exc.value.code == "llm_empty_response"


def test_llm_factory():
    settings = Settings(
        _env_file=None,
        llm_provider="ollama",
        ollama_model="mimo-v2.6:latest",
    )

    provider = build_llm_provider(settings)

    assert provider.provider_name == "ollama"
    assert provider.model_name == "mimo-v2.6:latest"


def test_llm_factory_rejects_unsupported_provider():
    settings = Settings(
        _env_file=None,
        llm_provider="unsupported",
    )

    with pytest.raises(LLMError) as exc:
        build_llm_provider(settings)

    assert exc.value.code == "unsupported_llm_provider"
