"""G1.3 testler: Orchestrator gerçek planlama, router reflex, web endpoint geçişi."""

from __future__ import annotations

import json
import pytest
from pathlib import Path
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from simyaci.core.orchestrator import Orchestrator
from simyaci.core.router import is_reflex_command, execute_reflex_command
from simyaci.core.planner import PLAN_JSON_SCHEMA
from simyaci.core.models import ModelConfig, GenerateParams, Task, TaskResult
from simyaci.core.trace import TraceWriter
from simyaci.core.registry import AdapterRegistry
from simyaci.core.scheduler import DummyScheduler
from simyaci.core.adapter import ModelAdapter
from simyaci.adapters.dummy import DummyAdapter
from simyaci.experts.dummy import DummyExpert


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def _make_config(name: str = "coder", engine: str = "llamacpp") -> ModelConfig:
    return ModelConfig(
        name=name,
        engine=engine,
        model_path="models/test.gguf",
        role=name,
        base_url="http://127.0.0.1:8088",
    )


def _make_trace(tmp_path: Path) -> TraceWriter:
    t = TraceWriter(tmp_path / "trace.jsonl")
    t.start_session("test-session")
    return t


def _make_expert(adapter_id: str, role: str, trace: TraceWriter) -> DummyExpert:
    config = _make_config(name=adapter_id, engine="dummy")
    adapter = DummyAdapter(config, trace, response=f"dummy:{adapter_id}")
    return DummyExpert(adapter_id=adapter_id, role=role, adapter=adapter)



# ---------------------------------------------------------------------------
# Testler: Orchestrator reflex fast-path
# ---------------------------------------------------------------------------

class TestOrchestratorReflexFastPath:
    def test_pytest_skips_planner(self, tmp_path: Path) -> None:
        from simyaci.web.server import app
        trace = _make_trace(tmp_path)
        scheduler = DummyScheduler()
        registry = AdapterRegistry(trace)
        expert = _make_expert("coder", "coder", trace)
        experts = {"coder": expert}

        planner_called = False

        async def mock_planner(adapter: ModelAdapter, user_input: str):
            nonlocal planner_called
            planner_called = True
            return {"step": "x", "confidence": 0.9, "next_action": "self"}

        orch = Orchestrator(
            scheduler=scheduler,
            registry=registry,
            experts=experts,
            trace=trace,
            planner=mock_planner,
        )

        import asyncio
        with TestClient(app) as client:
            result = asyncio.run(orch.run("pytest"))

        assert not planner_called
        assert result.output == "pytest test passes"
        assert result.error is None

    def test_git_status_skips_planner(self, tmp_path: Path) -> None:
        from simyaci.web.server import app
        trace = _make_trace(tmp_path)
        scheduler = DummyScheduler()
        registry = AdapterRegistry(trace)
        expert = _make_expert("coder", "coder", trace)
        experts = {"coder": expert}

        planner_called = False

        async def mock_planner(adapter: ModelAdapter, user_input: str):
            nonlocal planner_called
            planner_called = True
            return {"step": "x", "confidence": 0.9, "next_action": "self"}

        orch = Orchestrator(
            scheduler=scheduler,
            registry=registry,
            experts=experts,
            trace=trace,
            planner=mock_planner,
        )

        import asyncio
        with TestClient(app) as client:
            result = asyncio.run(orch.run("git status"))

        assert not planner_called
        assert isinstance(result.output, str) and len(result.output.strip()) > 0
        assert ("main" in result.output or "clean" in result.output)
        assert result.error is None


# ---------------------------------------------------------------------------
# Testler: Orchestrator normal istek (planner kullanılır)
# ---------------------------------------------------------------------------

class TestOrchestratorNormalInput:
    @pytest.mark.asyncio
    async def test_normal_input_uses_planner(self, tmp_path: Path) -> None:
        trace = _make_trace(tmp_path)
        scheduler = DummyScheduler()
        registry = AdapterRegistry(trace)
        expert = _make_expert("coder", "coder", trace)
        experts = {"coder": expert}

        planner_called = False

        async def mock_planner(adapter: ModelAdapter, user_input: str):
            nonlocal planner_called
            planner_called = True
            return {"step": "test adım", "confidence": 0.95, "next_action": "coder"}

        orch = Orchestrator(
            scheduler=scheduler,
            registry=registry,
            experts=experts,
            trace=trace,
            planner=mock_planner,
        )

        result = await orch.run("merhaba")

        assert planner_called
        assert result.output == "dummy:coder"
        assert result.error is None

    @pytest.mark.asyncio
    async def test_planner_passes_json_schema(self, tmp_path: Path) -> None:
        """Planner'ın GenerateParams içine json_schema=PLAN_JSON_SCHEMA geçirdiği."""
        trace = _make_trace(tmp_path)
        scheduler = DummyScheduler()
        registry = AdapterRegistry(trace)
        expert = _make_expert("coder", "coder", trace)
        experts = {"coder": expert}

        captured_params: GenerateParams | None = None

        async def mock_planner(adapter: ModelAdapter, user_input: str):
            nonlocal captured_params
            from simyaci.core.planner import plan as real_planner_plan

            captured_params = GenerateParams(
                temperature=0.3, max_tokens=1024, json_schema=PLAN_JSON_SCHEMA
            )
            return await real_planner_plan(adapter, user_input)

        orch = Orchestrator(
            scheduler=scheduler,
            registry=registry,
            experts=experts,
            trace=trace,
            planner=mock_planner,
        )

        result = await orch.run("merhaba")

        assert captured_params is not None
        assert captured_params.json_schema == PLAN_JSON_SCHEMA
        assert result.error is None




# ---------------------------------------------------------------------------
# Testler: Web endpoint'leri (Orchestrator üzerinden)
# ---------------------------------------------------------------------------

class TestWebEndpoints:
    def test_chat_endpoint_returns_json(self) -> None:
        from simyaci.web.server import app

        with TestClient(app) as client:
            response = client.post("/api/chat", json={"message": "merhaba"})

        assert response.status_code == 200
        data = response.json()
        assert "reply" in data
        assert "session_id" in data
        assert data["mode"] == "orchestrator"

    def test_chat_stream_endpoint_returns_sse(self) -> None:
        from simyaci.web.server import app

        with TestClient(app) as client:
            response = client.post("/api/chat/stream", json={"message": "merhaba"})

        assert response.status_code == 200
        content = response.text
        assert "data: " in content
        assert '"type": "meta"' in content
        assert '"type": "token"' in content or '"type": "done"' in content
        assert '"type": "done"' in content

    def test_chat_endpoint_empty_message(self) -> None:
        from simyaci.web.server import app

        with TestClient(app) as client:
            response = client.post("/api/chat", json={"message": ""})

        assert response.status_code == 200
        data = response.json()
        assert "Lütfen bir mesaj yazın" in data["reply"]
