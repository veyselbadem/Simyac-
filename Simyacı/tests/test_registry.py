"""AdapterRegistry testleri."""

from __future__ import annotations

from pathlib import Path

import pytest

from simyaci.adapters.dummy import DummyAdapter
from simyaci.core.models import ModelConfig
from simyaci.core.registry import AdapterRegistry
from simyaci.core.trace import TraceWriter


@pytest.fixture
def tmp_toml(tmp_path: Path) -> Path:
    content = """
[engine.llamacpp]
backend = "llama-cpp-python"

[adapters.orchestrator]
name = "orchestrator"
engine = "llamacpp"
model_path = "models/qwen3.5-9b-q4.gguf"
role = "self"
priority = 1
n_ctx = 8192
n_gpu_layers = -1

[adapters.coder]
name = "coder"
engine = "llamacpp"
model_path = "models/qwen2.5-coder-7b-q4.gguf"
role = "coder"
priority = 2
n_ctx = 8192
n_gpu_layers = -1
"""
    p = tmp_path / "simyaci.toml"
    p.write_text(content, encoding="utf-8")
    return p


@pytest.fixture
def trace(tmp_path: Path) -> TraceWriter:
    t = TraceWriter(tmp_path / "trace.jsonl")
    t.start_session("test-session")
    return t


def test_from_toml_loads_two_adapters(tmp_toml: Path, trace: TraceWriter) -> None:
    registry = AdapterRegistry.from_toml(tmp_toml, trace)
    configs = {cid: registry.get_config(cid) for cid in ["orchestrator", "coder"]}
    assert configs["orchestrator"].name == "orchestrator"
    assert configs["orchestrator"].role == "self"
    assert configs["coder"].name == "coder"
    assert configs["coder"].role == "coder"


def test_register_unregister_get(tmp_toml: Path, trace: TraceWriter) -> None:
    registry = AdapterRegistry.from_toml(tmp_toml, trace)

    adapter = DummyAdapter(
        ModelConfig(
            name="orchestrator",
            engine="llamacpp",
            model_path="models/qwen3.5-9b-q4.gguf",
            role="self",
        ),
        trace,
    )
    registry.register(adapter)

    assert "orchestrator" in registry.list_ids()
    assert registry.get("orchestrator") is adapter

    registry.unregister("orchestrator")
    assert "orchestrator" not in registry.list_ids()

    with pytest.raises(KeyError):
        registry.get("orchestrator")


def test_get_unknown_adapter_raises_keyerror(trace: TraceWriter) -> None:
    registry = AdapterRegistry(trace)
    with pytest.raises(KeyError):
        registry.get("nonexistent")


def test_list_ids_empty(trace: TraceWriter) -> None:
    registry = AdapterRegistry(trace)
    assert registry.list_ids() == []