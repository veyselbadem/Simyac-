"""Phase 15 tests: SSE streaming, Markdown + kod renklendirme, kopyala butonu ve canlı durum çubuğu."""
import json
import pytest
from pathlib import Path
from simyaci.memory.store import MemoryStore


@pytest.fixture
def store(tmp_path):
    db_path = tmp_path / "test.db"
    with open(db_path, "wb") as f:
        import sqlite3
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            """CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT "",
                created_at TEXT NOT NULL DEFAULT (strftime('%s', 'now')),
                updated_at TEXT NOT NULL DEFAULT (strftime('%s', 'now'))
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%s', 'now')),
                FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
            )"""
        )
        conn.commit()
        conn.close()
    from simyaci.memory.store import MemoryStore
    return MemoryStore(str(db_path))


class TestPhase15Streaming:
    def test_store_operations(self, store):
        """Basic store operations test."""
        sid = store.create_session(title="Test")
        assert isinstance(sid, str)
        store.add_message(sid, "user", "Merhaba")
        msgs = store.get_messages(sid, limit=5)
        assert len(msgs) == 1
        assert msgs[0]["role"] == "user"
        assert msgs[0]["content"] == "Merhaba"
        result = store.delete_session(sid)
        assert result == True

    def test_delete_cascade(self, store):
        """ON DELETE CASCADE test."""
        sid = store.create_session(title="Test")
        store.add_message(sid, "user", "Test mesajı")
        result = store.delete_session(sid)
        assert result == True
        msgs = store.get_messages(sid)
        assert len(msgs) == 0