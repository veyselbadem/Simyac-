"""LlamaServerAdapter testleri (httpx.MockTransport ile, gerçek sunucuya ihtiyaç duymadan)."""

from __future__ import annotations

import json
import pytest
import httpx
from pathlib import Path

from simyaci.adapters.llama_server import LlamaServerAdapter
from simyaci.adapters.dummy import DummyAdapter
from simyaci.core.models import ModelConfig, GenerateParams
from simyaci.core.registry import AdapterRegistry
from simyaci.core.trace import TraceWriter
from simyaci.core.planner import PLAN_JSON_SCHEMA, plan as planner_plan


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def _make_config(
    name: str = "test-model",
    engine: str = "llamacpp",
    base_url: str = "http://127.0.0.1:8088",
    model_path: str = "models/test.gguf",
) -> ModelConfig:
    return ModelConfig(
        name=name,
        engine=engine,
        model_path=model_path,
        role="self",
        base_url=base_url,
    )


def _make_trace(tmp_path: Path) -> TraceWriter:
    t = TraceWriter(tmp_path / "trace.jsonl")
    t.start_session("test-session")
    return t


# ---------------------------------------------------------------------------
# Mock transport factory'ları
# ---------------------------------------------------------------------------

def _health_ok_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/health":
        return httpx.Response(200, json={"status": "ok"})
    return httpx.Response(404)


def _health_fail_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/health":
        return httpx.Response(503, json={"status": "unhealthy"})
    return httpx.Response(404)


def _health_and_generate_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/health":
        return httpx.Response(200, json={"status": "ok"})
    if path == "/v1/chat/completions":
        body = json.loads(request.content)
        assert body["stream"] is False
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "Merhaba, bu bir test cevabıdır."}}
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 8},
            },
        )
    return httpx.Response(404)


def _health_and_generate_stream_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/health":
        return httpx.Response(200, json={"status": "ok"})
    if path == "/v1/chat/completions":
        body = json.loads(request.content)
        assert body["stream"] is True
        chunks = ["Merhaba, ", "bu ", "bir ", "stream ", "testidir."]
        lines = []
        for chunk in chunks:
            lines.append(f"data: {json.dumps({'choices': [{'delta': {'content': chunk}}]})}")
        lines.append("data: [DONE]")
        body_text = "\n".join(lines) + "\n"
        return httpx.Response(200, content=body_text, headers={"content-type": "text/event-stream"})
    return httpx.Response(404)


# ---------------------------------------------------------------------------
# Testler
# ---------------------------------------------------------------------------

class TestLlamaServerAdapterLoad:
    def test_load_success(self, tmp_path: Path) -> None:
        transport = httpx.MockTransport(_health_ok_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        asyncio.run(adapter.load())

        assert adapter.is_loaded() is True

    def test_load_connection_error(self, tmp_path: Path) -> None:
        # Geçersiz port, bağlantı hatası
        config = _make_config(base_url="http://127.0.0.1:19999")
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path))

        import asyncio
        with pytest.raises(RuntimeError):
            asyncio.run(adapter.load())

        assert adapter.is_loaded() is False

    def test_load_non_200(self, tmp_path: Path) -> None:
        transport = httpx.MockTransport(_health_fail_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        with pytest.raises(RuntimeError):
            asyncio.run(adapter.load())

        assert adapter.is_loaded() is False


class TestLlamaServerAdapterUnload:
    def test_unload_marks_not_loaded(self, tmp_path: Path) -> None:
        transport = httpx.MockTransport(_health_ok_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        asyncio.run(adapter.load())
        assert adapter.is_loaded() is True

        asyncio.run(adapter.unload())
        assert adapter.is_loaded() is False
        assert adapter._client is None


class TestLlamaServerAdapterGenerate:
    def test_generate_returns_result(self, tmp_path: Path) -> None:
        transport = httpx.MockTransport(_health_and_generate_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        asyncio.run(adapter.load())

        params = GenerateParams(temperature=0.7, max_tokens=256)
        result = asyncio.run(adapter.generate("Merhaba", params))

        assert isinstance(result.text, str)
        assert "Merhaba" in result.text or "test cevabıdır" in result.text
        assert result.tokens_in == 10
        assert result.tokens_out == 8
        assert result.finish_reason == "stop"

    def test_generate_not_loaded_raises(self, tmp_path: Path) -> None:
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path))

        import asyncio
        with pytest.raises(RuntimeError):
            asyncio.run(adapter.generate("Merhaba", GenerateParams()))


class TestLlamaServerAdapterGenerateStream:
    def test_generate_stream_yields_chunks(self, tmp_path: Path) -> None:
        transport = httpx.MockTransport(_health_and_generate_stream_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        asyncio.run(adapter.load())

        params = GenerateParams(temperature=0.7, max_tokens=256)
        chunks = []

        async def _collect() -> None:
            async for chunk in adapter.generate_stream("Merhaba", params):
                chunks.append(chunk)

        asyncio.run(_collect())

        assert chunks == ["Merhaba, ", "bu ", "bir ", "stream ", "testidir."]

    def test_generate_stream_not_loaded_raises(self, tmp_path: Path) -> None:
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path))

        import asyncio

        async def _collect() -> None:
            async for _ in adapter.generate_stream("Merhaba", GenerateParams()):
                pass

        with pytest.raises(RuntimeError):
            asyncio.run(_collect())


class TestAdapterRegistryFactory:
    def test_create_adapter_llamacpp(self, tmp_path: Path) -> None:
        registry = AdapterRegistry(_make_trace(tmp_path))
        config = _make_config(name="orchestrator", engine="llamacpp")
        registry._configs["orchestrator"] = config

        adapter = registry.create_adapter("orchestrator")
        assert isinstance(adapter, LlamaServerAdapter)
        assert adapter.base_url == "http://127.0.0.1:8088"
        assert "orchestrator" in registry.list_ids()

    def test_create_adapter_use_dummy(self, tmp_path: Path) -> None:
        registry = AdapterRegistry(_make_trace(tmp_path))
        config = _make_config(name="coder", engine="llamacpp")
        registry._configs["coder"] = config

        adapter = registry.create_adapter("coder", use_dummy=True)
        assert isinstance(adapter, DummyAdapter)
        assert "coder" in registry.list_ids()

    def test_create_adapter_engine_dummy(self, tmp_path: Path) -> None:
        registry = AdapterRegistry(_make_trace(tmp_path))
        config = _make_config(name="reflex", engine="dummy")
        registry._configs["reflex"] = config

        adapter = registry.create_adapter("reflex")
        assert isinstance(adapter, DummyAdapter)

    def test_create_adapter_unknown_engine_raises(self, tmp_path: Path) -> None:
        registry = AdapterRegistry(_make_trace(tmp_path))
        config = _make_config(name="bad", engine="unknown-engine")
        registry._configs["bad"] = config

        with pytest.raises(ValueError):
            registry.create_adapter("bad")


# ---------------------------------------------------------------------------
# Payload yakalayıcı mock handler (json_schema / image_url doğrulaması için)
# ---------------------------------------------------------------------------

_captured_payload: dict | None = None


def _capture_payload_handler(request: httpx.Request) -> httpx.Response:
    global _captured_payload
    if request.method == "POST" and request.content:
        _captured_payload = json.loads(request.content)
    path = request.url.path
    if path == "/health":
        return httpx.Response(200, json={"status": "ok"})
    if path == "/v1/chat/completions":
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": '{"step": "test", "confidence": 0.9, "next_action": "do it"}'}}
                ],
                "usage": {"prompt_tokens": 5, "completion_tokens": 10},
            },
        )
    return httpx.Response(404)


# ---------------------------------------------------------------------------
# G1.2 testler: json_schema
# ---------------------------------------------------------------------------

class TestLlamaServerAdapterJsonSchema:
    def test_generate_includes_response_format(self, tmp_path: Path) -> None:
        global _captured_payload
        _captured_payload = None
        transport = httpx.MockTransport(_capture_payload_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        asyncio.run(adapter.load())

        schema = {"type": "object", "properties": {"x": {"type": "string"}}}
        params = GenerateParams(temperature=0.2, max_tokens=256, json_schema=schema)
        asyncio.run(adapter.generate("Merhaba", params))

        assert _captured_payload is not None
        rf = _captured_payload.get("response_format")
        assert rf is not None
        assert rf["type"] == "json_schema"
        assert rf["json_schema"]["name"] == "simyaci_schema"
        assert rf["json_schema"]["strict"] is True
        assert rf["json_schema"]["schema"] == schema

    def test_generate_without_json_schema_no_response_format(self, tmp_path: Path) -> None:
        global _captured_payload
        _captured_payload = None
        transport = httpx.MockTransport(_capture_payload_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        asyncio.run(adapter.load())

        params = GenerateParams(temperature=0.2, max_tokens=256)
        asyncio.run(adapter.generate("Merhaba", params))

        assert _captured_payload is not None
        assert "response_format" not in _captured_payload


# ---------------------------------------------------------------------------
# G1.2 testler: images (çok kipli içerik)
# ---------------------------------------------------------------------------

class TestLlamaServerAdapterImages:
    def test_generate_with_images_uses_multimodal_content(self, tmp_path: Path) -> None:
        global _captured_payload
        _captured_payload = None
        transport = httpx.MockTransport(_capture_payload_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        asyncio.run(adapter.load())

        images = ["data:image/png;base64,abc123", "https://example.com/img.jpg"]
        params = GenerateParams(temperature=0.2, max_tokens=256, images=images)
        asyncio.run(adapter.generate("Bu görselleri açıkla", params))

        assert _captured_payload is not None
        messages = _captured_payload["messages"]
        assert len(messages) == 1
        content = messages[0]["content"]
        assert isinstance(content, list)
        assert content[0] == {"type": "text", "text": "Bu görselleri açıkla"}
        assert content[1] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,abc123"}}
        assert content[2] == {"type": "image_url", "image_url": {"url": "https://example.com/img.jpg"}}

    def test_generate_without_images_uses_plain_string(self, tmp_path: Path) -> None:
        global _captured_payload
        _captured_payload = None
        transport = httpx.MockTransport(_capture_payload_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        asyncio.run(adapter.load())

        params = GenerateParams(temperature=0.2, max_tokens=256)
        asyncio.run(adapter.generate("Merhaba", params))

        assert _captured_payload is not None
        messages = _captured_payload["messages"]
        assert messages[0]["content"] == "Merhaba"
        assert isinstance(messages[0]["content"], str)

    def test_generate_stream_with_images_uses_multimodal_content(self, tmp_path: Path) -> None:
        global _captured_payload
        _captured_payload = None
        transport = httpx.MockTransport(_capture_payload_handler)
        config = _make_config()
        adapter = LlamaServerAdapter(config, _make_trace(tmp_path), client=httpx.AsyncClient(transport=transport))

        import asyncio
        asyncio.run(adapter.load())

        images = ["data:image/png;base64,abc123"]
        params = GenerateParams(temperature=0.2, max_tokens=256, images=images)

        async def _collect() -> None:
            async for _ in adapter.generate_stream("Açıklama", params):
                pass

        asyncio.run(_collect())

        assert _captured_payload is not None
        content = _captured_payload["messages"][0]["content"]
        assert isinstance(content, list)
        assert content[0] == {"type": "text", "text": "Açıklama"}
        assert content[1] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,abc123"}}


# ---------------------------------------------------------------------------
# G1.2 testler: Planner json_schema geçişi
# ---------------------------------------------------------------------------

class _CaptureAdapter:
    """generate() çağrılarında kullanılan GenerateParams'ı yakalayan test adaptörü."""

    def __init__(self) -> None:
        self._loaded = False
        self.captured_params: GenerateParams | None = None
        self.captured_prompt: str | None = None

    def is_loaded(self) -> bool:
        return self._loaded

    async def load(self) -> None:
        self._loaded = True

    async def unload(self) -> None:
        self._loaded = False

    async def generate(self, prompt: str, params: GenerateParams) -> GenerateParams:
        self.captured_prompt = prompt
        self.captured_params = params
        from simyaci.core.models import GenerateResult

        return GenerateResult(
            text='{"step": "test adım", "confidence": 0.95, "next_action": "işle"}',
            tokens_in=10,
            tokens_out=20,
            finish_reason="stop",
        )

    async def generate_stream(self, prompt: str, params: GenerateParams):
        raise NotImplementedError


class TestPlannerJsonSchema:
    @pytest.mark.asyncio
    async def test_plan_passes_json_schema_to_adapter(self) -> None:
        capture = _CaptureAdapter()
        result = await planner_plan(capture, "Bir dosya oluştur")

        assert capture.captured_params is not None
        assert capture.captured_params.json_schema == PLAN_JSON_SCHEMA
        assert result == {
            "step": "test adım",
            "confidence": 0.95,
            "next_action": "işle",
        }