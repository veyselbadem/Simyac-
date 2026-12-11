"""Unit test for VRAMScheduler: CPU models must not be unloaded when a GPU model is acquired."""

import pytest

from simyaci.core.scheduler import VRAMScheduler
from simyaci.core.registry import AdapterRegistry
from simyaci.core.trace import TraceWriter
from simyaci.core.models import ModelConfig


class _DummyAdapter:
    """Minimal adapter pretending to have load/unload."""

    def __init__(self, config: ModelConfig, trace: TraceWriter):
        self.config = config
        self.trace = trace
        self._unloaded = False

    async def load(self):
        pass

    async def unload(self):
        self._unloaded = True

    async def acquire(self, *args, **kwargs):
        pass

    async def release(self, *args, **kwargs):
        pass


@pytest.mark.asyncio
async def test_vramscheduler_cpu_not_unloaded_when_gpu_loaded():
    import tempfile
    from pathlib import Path
    tmp = Path(tempfile.mkdtemp())
    trace = TraceWriter(tmp / "trace.jsonl")
    trace.start_session("test")
    registry = AdapterRegistry(trace)

    cpu_config = ModelConfig(
        name="reflex", engine="llamacpp", model_path="models/qwen2.5-0.5b-q4.gguf",
        role="reflex", device="cpu"
    )
    gpu_config = ModelConfig(
        name="orchestrator", engine="llamacpp", model_path="models/qwen3.5-9b-q4.gguf",
        role="orchestrator", device="gpu"
    )

    cpu_adapter = _DummyAdapter(cpu_config, trace)
    gpu_adapter = _DummyAdapter(gpu_config, trace)

    registry.register(cpu_adapter)
    registry.register(gpu_adapter)

    sched = VRAMScheduler(registry, trace, idle_timeout_s=60, monitor_interval_s=5)

    # Acquire the CPU (reflex) model first, then release it to simulate CPU‑resident state
    await sched.acquire("reflex")
    print(f"active_id after acquire reflex: {sched.active_id()}", flush=True)
    await sched.release("reflex")
    print(f"active_id after release reflex: {sched.active_id()}", flush=True)

    # Now acquire the GPU model; CPU should stay resident
    await sched.acquire("orchestrator")
    print(f"active_id after acquire orchestrator: {sched.active_id()}", flush=True)
    assert sched.active_id() == "orchestrator", "Active ID should be the GPU model"

    # The CPU model must NOT have been unloaded
    assert not cpu_adapter._unloaded, "CPU model was unexpectedly unloaded during GPU acquisition"

    # Clean shutdown
    await sched.shutdown()
