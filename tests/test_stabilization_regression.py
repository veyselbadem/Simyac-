from __future__ import annotations

import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from simyaci.web import server


def test_resolve_memory_db_path_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIMYACI_DB_PATH", "memory/custom_override.db")
    assert server._resolve_memory_db_path() == "memory/custom_override.db"

    monkeypatch.delenv("SIMYACI_DB_PATH", raising=False)
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "tests/test_stabilization_regression.py::test_resolve_memory_db_path_priority")
    assert server._resolve_memory_db_path() == "memory/test.db"

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert server._resolve_memory_db_path() == "memory/simyaci.db"


@pytest.mark.asyncio
async def test_stream_empty_emits_valid_sse_data_lines() -> None:
    chunks = [item async for item in server._stream_empty("")]
    assert len(chunks) >= 3
    assert all(line.startswith("data: ") and line.endswith("\n\n") for line in chunks)

    payloads = [json.loads(line[len("data: ") :].strip()) for line in chunks]
    types = [p.get("type") for p in payloads]
    assert types[0] == "meta"
    assert "token" in types
    assert types[-1] == "done"


def test_extract_reasoning_and_content_splits_think_blocks() -> None:
    raw = "<think>Adım 1: plan kur.\nAdım 2: yanıt yaz.</think>Merhaba, sistem hazır."
    reasoning, content = server._extract_reasoning_and_content(raw)
    assert "Adım 1: plan kur." in reasoning
    assert "Adım 2: yanıt yaz." in reasoning
    assert "<think>" not in content
    assert content.strip() == "Merhaba, sistem hazır."


def test_status_and_delete_session_404_via_test_client(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "simyaci_test.db"
    monkeypatch.setenv("SIMYACI_DB_PATH", str(db_file))

    fake_orchestrator = MagicMock()
    fake_orchestrator.run = AsyncMock(return_value=MagicMock(output="Tamam"))

    async def _fake_stream(_msg, history=None, preferred_role=None):
        yield "<think>Analiz ediliyor...</think>Akış yanıtı"

    fake_orchestrator.run_stream = _fake_stream

    with (
        patch.object(server, "_check_endpoint_health", side_effect=lambda _url, port, timeout=0.6: port == 8088),
        patch.object(
            server,
            "_query_gpu_metrics",
            return_value={
                "vram_used_mb": 4096,
                "vram_total_mb": 8151,
                "vram_free_mb": 4055,
                "gpu_util_pct": 42,
                "gpu_temp_c": 58,
            },
        ),
    ):
        with TestClient(server.app) as client:
            client.app.state.orchestrator = fake_orchestrator

            status_resp = client.get("/api/status")
            assert status_resp.status_code == 200
            status_json = status_resp.json()
            assert status_json["gpu_online"] is True
            assert status_json["reflex_online"] is False
            assert status_json["vram_used_mb"] == 4096
            assert status_json["vram_total_mb"] == 8151
            assert status_json["vram_free_mb"] == 4055
            assert status_json["gpu_util_pct"] == 42
            assert status_json["gpu_temp_c"] == 58

            missing_del = client.delete("/api/sessions/nonexistent-session-id-999")
            assert missing_del.status_code == 404

            empty_stream = client.post("/api/chat/stream", json={"message": ""})
            assert empty_stream.status_code == 200
            sse_lines = [ln for ln in empty_stream.text.splitlines() if ln.startswith("data: ")]
            assert len(sse_lines) >= 3

            chat_stream = client.post("/api/chat/stream", json={"message": "Durum nedir?"})
            assert chat_stream.status_code == 200
            stream_events = [
                json.loads(ln[len("data: ") :].strip())
                for ln in chat_stream.text.splitlines()
                if ln.startswith("data: ")
            ]
            assert any(ev.get("type") == "reasoning" for ev in stream_events)
            assert any(ev.get("type") == "token" and "Akış yanıtı" in ev.get("content", "") for ev in stream_events)


def test_stream_fallback_to_live_bridge_on_empty_or_error_orchestrator(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Orchestrator boş yanıt veya hata verdiğinde /api/chat/stream live_bridge (8089 reflex) fallback kullanmalı."""
    db_file = tmp_path / "simyaci_fallback_test.db"
    monkeypatch.setenv("SIMYACI_DB_PATH", str(db_file))
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    class _EmptyOrchestrator:
        async def run_stream(self, _msg, history=None, preferred_role=None):
            if False:
                yield ""

    class _FailingOrchestrator:
        async def run_stream(self, _msg, history=None, preferred_role=None):
            raise RuntimeError("8088 GPU unavailable")
            yield ""

    class _FakeLiveBridge:
        mode = "live"

        async def chat_stream(self, _msg, history=None, mode="auto"):
            yield {"type": "reasoning", "content": "8089 reflex yedek hattı devrede.", "mode": mode}
            yield {"type": "token", "content": "Reflex yedek yanıtı (" + str(mode) + ")", "mode": mode}

    fake_bridge = _FakeLiveBridge()

    with (
        patch.object(server, "_offline_mode", False),
        patch.object(server, "_check_endpoint_health", return_value=False),
        patch.object(
            server,
            "_query_gpu_metrics",
            return_value={
                "vram_used_mb": 0,
                "vram_total_mb": 8151,
                "vram_free_mb": 8151,
                "gpu_util_pct": 0,
                "gpu_temp_c": None,
            },
        ),
    ):
        # 1) Orchestrator boş döndüğünde fallback
        with TestClient(server.app) as client:
            monkeypatch.setattr(server, "live_bridge", fake_bridge)
            client.app.state.live_bridge = fake_bridge
            client.app.state.orchestrator = _EmptyOrchestrator()
            resp_empty = client.post("/api/chat/stream", json={"message": "selam", "mode": "reflex"})
            assert resp_empty.status_code == 200
            events_empty = [
                json.loads(ln[len("data: ") :].strip())
                for ln in resp_empty.text.splitlines()
                if ln.startswith("data: ")
            ]
            assert any(ev.get("type") == "reasoning" for ev in events_empty)
            tokens_empty = "".join(ev.get("content", "") for ev in events_empty if ev.get("type") == "token")
            assert "Reflex yedek yanıtı" in tokens_empty
            assert any(ev.get("type") == "done" for ev in events_empty)

        # 2) Orchestrator hata verdiğinde fallback
        with TestClient(server.app) as client:
            monkeypatch.setattr(server, "live_bridge", fake_bridge)
            client.app.state.live_bridge = fake_bridge
            client.app.state.orchestrator = _FailingOrchestrator()
            resp_err = client.post("/api/chat/stream", json={"message": "mimari özetle"})
            assert resp_err.status_code == 200
            events_err = [
                json.loads(ln[len("data: ") :].strip())
                for ln in resp_err.text.splitlines()
                if ln.startswith("data: ")
            ]
            assert any(ev.get("type") == "reasoning" for ev in events_err)
            tokens_err = "".join(ev.get("content", "") for ev in events_err if ev.get("type") == "token")
            assert "Reflex yedek yanıtı" in tokens_err
            assert any(ev.get("type") == "done" for ev in events_err)

