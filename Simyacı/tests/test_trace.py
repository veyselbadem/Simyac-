"""TraceWriter testleri."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from simyaci.core.trace import TraceWriter


def test_log_writes_jsonl_with_iso_ts(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    t = TraceWriter(path)
    t.start_session("s1")
    t.log("adapter.load", adapter_id="orchestrator", model="qwen3.5-9b")
    t.log("generate.start", adapter_id="orchestrator", tokens_in=100)
    t.close()

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2

    for line in lines:
        record = json.loads(line)
        assert "ts" in record
        assert "event" in record
        # ISO8601 doğrulanabilir
        datetime.strptime(record["ts"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

    assert json.loads(lines[0])["event"] == "adapter.load"
    assert json.loads(lines[1])["event"] == "generate.start"


def test_close_flushes_file(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    t = TraceWriter(path)
    t.start_session("s1")
    t.log("test.event", value=42)
    t.close()

    # Dosya kapalı, yeniden açılarak okunabilir
    content = path.read_text(encoding="utf-8")
    assert "test.event" in content
    assert '"value": 42' in content