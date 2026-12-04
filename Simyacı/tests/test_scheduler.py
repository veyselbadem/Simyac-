"""VRAMScheduler testleri."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from simyaci.adapters.dummy import DummyAdapter
from simyaci.core.models import ModelConfig
from simyaci.core.registry import AdapterRegistry
from simyaci.core.scheduler import VRAMScheduler
from simyaci.core.trace import TraceWriter


def make_scheduler(tmp_path: Path, session_id: str = "test-session", idle_timeout_s: float = 60.0, monitor_interval_s: float = 5.0):
    trace = TraceWriter(tmp_path / "trace.jsonl")
    trace.start_session(session_id)
    registry = AdapterRegistry(trace)

    config_a = ModelConfig(
        name="A", engine="llamacpp", model_path="models/A.gguf", role="self"
    )
    config_b = ModelConfig(
        name="B", engine="llamacpp", model_path="models/B.gguf", role="self"
    )
    adapter_a = DummyAdapter(config_a, trace, response="A")
    adapter_b = DummyAdapter(config_b, trace, response="B")
    registry.register(adapter_a)
    registry.register(adapter_b)

    sched = VRAMScheduler(registry, trace, idle_timeout_s=idle_timeout_s, monitor_interval_s=monitor_interval_s)
    return sched, trace, tmp_path, adapter_a, adapter_b



@pytest.mark.asyncio
async def test_acquire_single_adapter(tmp_path: Path) -> None:
    sched, trace, tmp_path, adapter_a, adapter_b = make_scheduler(tmp_path)

    await sched.acquire("A")
    assert adapter_a.is_loaded() is True
    assert adapter_b.is_loaded() is False
    assert sched.active_id() == "A"

    await sched.release("A")
    await sched.acquire("B")
    assert adapter_a.is_loaded() is False
    assert adapter_b.is_loaded() is True
    assert sched.active_id() == "B"

    await sched.shutdown()
    trace.close()
    lines = (tmp_path / "trace.jsonl").read_text(encoding="utf-8").strip().splitlines()
    events = [json.loads(line)["event"] for line in lines]
    assert "adapter.swap" in events


@pytest.mark.asyncio
async def test_acquire_same_adapter_refcount(tmp_path: Path) -> None:
    sched, trace, tmp_path, adapter_a, _ = make_scheduler(tmp_path)

    await sched.acquire("A")
    await sched.acquire("A")
    assert sched._refcount == 2
    assert adapter_a.is_loaded() is True

    await sched.release("A")
    assert sched._refcount == 1
    assert adapter_a.is_loaded() is True

    await sched.release("A")
    assert sched._refcount == 0
    assert adapter_a.is_loaded() is True

    await sched.shutdown()
    trace.close()


@pytest.mark.asyncio
async def test_idle_unload(tmp_path: Path) -> None:
    _, _, tmp_path, _, _ = make_scheduler(tmp_path)

    trace2 = TraceWriter(tmp_path / "trace2.jsonl")
    trace2.start_session("test-session-2")
    registry2 = AdapterRegistry(trace2)
    config_a = ModelConfig(
        name="A", engine="llamacpp", model_path="models/A.gguf", role="self"
    )
    adapter_a2 = DummyAdapter(config_a, trace2, response="A")
    registry2.register(adapter_a2)
    sched2 = VRAMScheduler(
        registry2, trace2, idle_timeout_s=0.1, monitor_interval_s=0.05
    )

    await sched2.acquire("A")
    assert adapter_a2.is_loaded() is True
    await sched2.release("A")
    await asyncio.sleep(0.4)
    assert adapter_a2.is_loaded() is False
    assert sched2.active_id() is None

    await sched2.shutdown()
    trace2.close()
    lines = (tmp_path / "trace2.jsonl").read_text(encoding="utf-8").strip().splitlines()
    events = [json.loads(line)["event"] for line in lines]
    assert "scheduler.idle_unload" in events


@pytest.mark.asyncio
async def test_acquire_load_failure(tmp_path: Path) -> None:
    sched, trace, tmp_path, adapter_a, adapter_b = make_scheduler(tmp_path)

    config_fail = ModelConfig(
        name="Fail", engine="llamacpp", model_path="models/Fail.gguf", role="self"
    )
    adapter_fail = DummyAdapter(
        config_fail, trace, response="never", fail_on_load=True
    )
    sched._registry.register(adapter_fail)

    with pytest.raises(RuntimeError, match="dummy load failure"):
        await sched.acquire("Fail")

    assert sched.active_id() is None
    assert sched._refcount == 0

    await sched.acquire("B")
    assert sched.active_id() == "B"
    assert adapter_b.is_loaded() is True

    await sched.shutdown()
    trace.close()


@pytest.mark.asyncio
async def test_release_wrong_id_does_not_raise(tmp_path: Path) -> None:
    sched, trace, tmp_path, adapter_a, _ = make_scheduler(tmp_path)

    await sched.acquire("A")
    await sched.release("B")
    assert adapter_a.is_loaded() is True
    assert sched.active_id() == "A"

    await sched.shutdown()
    trace.close()
    lines = (tmp_path / "trace.jsonl").read_text(encoding="utf-8").strip().splitlines()
    events = [json.loads(line)["event"] for line in lines]
    assert "scheduler.release_mismatch" in events


@pytest.mark.asyncio
async def test_shutdown_unloads_active(tmp_path: Path) -> None:
    sched, trace, tmp_path, adapter_a, _ = make_scheduler(tmp_path)

    await sched.acquire("A")
    assert adapter_a.is_loaded() is True

    await sched.shutdown()
    assert adapter_a.is_loaded() is False
    assert sched.active_id() is None

    await sched.shutdown()
    trace.close()


@pytest.mark.asyncio
async def test_different_adapters_dont_deadlock(tmp_path: Path) -> None:
    sched, trace, tmp_path, adapter_a, adapter_b = make_scheduler(tmp_path)

    async def acquire_a():
        await sched.acquire("A")

    async def acquire_b():
        await sched.acquire("B")

    await asyncio.wait_for(
        asyncio.gather(acquire_a(), acquire_b()), timeout=2.0
    )

    active = sched.active_id()
    assert active in ("A", "B")
    if active == "A":
        assert adapter_b.is_loaded() is False
        assert adapter_a.is_loaded() is True
    else:
        assert adapter_a.is_loaded() is False
        assert adapter_b.is_loaded() is True

    await sched.shutdown()
    trace.close()