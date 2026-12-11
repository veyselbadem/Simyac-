from __future__ import annotations

from pathlib import Path

import pytest

from simyaci.adapters.dummy import DummyAdapter
from simyaci.core.models import ModelConfig
from simyaci.core.orchestrator import Orchestrator
from simyaci.core.registry import AdapterRegistry
from simyaci.core.scheduler import VRAMScheduler
from simyaci.core.trace import TraceWriter
from simyaci.experts.coder import CoderExpert
from simyaci.tools.registry import build_default_registry
from simyaci.tools.system_info_tool import SystemInfoTool


@pytest.mark.asyncio
async def test_desktop_filesystem_crud_and_sandbox(tmp_path: Path) -> None:
    desktop_dir = tmp_path / "OneDrive" / "Desktop"
    desktop_dir.mkdir(parents=True)

    reg = build_default_registry(allowed_roots=[desktop_dir])

    r1 = await reg.validate_and_execute("create_folder", {"path": "Ders_Notlari"})
    assert r1.ok

    r2 = await reg.validate_and_execute(
        "write_file",
        {"path": "Ders_Notlari/plan.txt", "content": "Merhaba Simyaci"},
    )
    assert r2.ok

    r3 = await reg.validate_and_execute("read_file", {"path": "Ders_Notlari/plan.txt"})
    assert r3.ok
    assert "Merhaba Simyaci" in r3.output

    r4 = await reg.validate_and_execute(
        "move_item",
        {"src": "Ders_Notlari/plan.txt", "dst": "Ders_Notlari/yeni_plan.txt"},
    )
    assert r4.ok
    assert (desktop_dir / "Ders_Notlari" / "yeni_plan.txt").is_file()

    # Sandbox disina cikma engellenmeli
    r_escape = await reg.validate_and_execute(
        "write_file",
        {"path": "../disari.txt", "content": "yasak"},
    )
    assert not r_escape.ok


@pytest.mark.asyncio
async def test_tools_schema_and_system_info() -> None:
    reg = build_default_registry()
    schemas = reg.get_tools_schema()
    names = {item["function"]["name"] for item in schemas}
    assert {"create_folder", "write_file", "read_file", "list_dir", "move_item", "system_info"}.issubset(names)

    sys_tool = SystemInfoTool()
    summary = sys_tool.get_summary("desktop")
    assert "Aktif Masaustu:" in summary


@pytest.mark.asyncio
async def test_orchestrator_run_stream_accepts_history(tmp_path: Path) -> None:
    trace = TraceWriter(tmp_path / "trace.jsonl")
    trace.start_session("test-session")
    registry = AdapterRegistry(trace)
    cfg = ModelConfig(name="orchestrator", engine="dummy", model_path="", role="orchestrator")
    adapter = DummyAdapter(cfg, trace)
    registry.register(adapter)
    scheduler = VRAMScheduler(registry, trace, idle_timeout_s=60, monitor_interval_s=5)
    expert = CoderExpert(adapter_id="orchestrator", role="coder", adapter=adapter)
    orch = Orchestrator(scheduler=scheduler, registry=registry, experts={"coder": expert}, trace=trace)

    chunks = []
    async for ch in orch.run_stream("merhaba", history=[{"role": "user", "content": "selam"}]):
        chunks.append(ch)
    trace.close()
    assert isinstance(chunks, list)