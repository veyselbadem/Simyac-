"""DummyAdapter generate_stream testleri."""

from __future__ import annotations

import pytest

from simyaci.adapters.dummy import DummyAdapter
from simyaci.core.models import GenerateParams, ModelConfig
from simyaci.core.trace import TraceWriter
from pathlib import Path


@pytest.fixture
def trace(tmp_path: Path):
    t = TraceWriter(tmp_path / "trace.jsonl")
    t.start_session("test-session")
    return t


@pytest.mark.asyncio
async def test_generate_stream_yields_chunks(trace) -> None:
    config = ModelConfig(
        name="test", engine="llamacpp", model_path="models/test.gguf", role="self"
    )
    adapter = DummyAdapter(
        config, trace, stream_chunks=["a", "b", "c"]
    )
    chunks = []
    async for chunk in adapter.generate_stream("x", GenerateParams()):
        chunks.append(chunk)
    assert chunks == ["a", "b", "c"]


@pytest.mark.asyncio
async def test_generate_stream_empty(trace) -> None:
    config = ModelConfig(
        name="test", engine="llamacpp", model_path="models/test.gguf", role="self"
    )
    adapter = DummyAdapter(config, trace, stream_chunks=[])
    chunks = []
    async for chunk in adapter.generate_stream("x", GenerateParams()):
        chunks.append(chunk)
    assert chunks == []