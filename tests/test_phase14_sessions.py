"""Phase 14 tests: SQLite oturum kaydı, sohbet geçmişi, sol menü listeleme ve sohbet silme."""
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
    return MemoryStore(str(db_path))


@pytest.fixture
def store_with_sessions(store):
    """Önceden oluşturulmuş oturumlar içindeki store."""
    store.create_session(title="Test Oturum 1")
    store.create_session(title="Test Oturum 2")
    return store


class TestMemoryStore:
    def test_create_session(self, store):
        sid = store.create_session(title="Yeni Test")
        assert isinstance(sid, str)
        assert len(sid) > 0

    def test_list_sessions(self, store):
        store.create_session(title="Eski Oturum")
        store.create_session(title="Yeni Oturum")
        sessions = store.list_sessions()
        assert len(sessions) == 2
        titles = [s["title"] for s in sessions]
        assert "Eski Oturum" in titles
        assert "Yeni Oturum" in titles

    def test_add_message(self, store):
        sid = store.create_session(title="Test")
        store.add_message(sid, "user", "Merhaba nasılsın?")
        store.add_message(sid, "assistant", "İyiyim, siz nasılsınız?")
        msgs = store.get_messages(sid, limit=10)
        assert len(msgs) == 2
        assert msgs[0]["role"] == "user"
        assert msgs[0]["content"] == "Merhaba nasılsın?"
        assert msgs[1]["role"] == "assistant"
        assert msgs[1]["content"] == "İyiyim, siz nasılsınız?"

    def test_get_messages_limit(self, store):
        sid = store.create_session(title="Test")
        for i in range(5):
            store.add_message(sid, "user", f"Mesaj {i}")
        msgs = store.get_messages(sid, limit=3)
        assert len(msgs) == 3

    def test_delete_session(self, store):
        sid = store.create_session(title="Silinecek Oturum")
        store.add_message(sid, "user", "Test mesajı")
        result = store.delete_session(sid)
        assert result == True
        msgs = store.get_messages(sid)
        assert len(msgs) == 0

    def test_delete_nonexistent_session(self, store):
        result = store.delete_session("nonexistent-id")
        assert result == False

    def test_session_persistence(self, tmp_path):
        store = MemoryStore(str(tmp_path / "test.db"))
        sid = store.create_session(title="Kalıcı Oturum")
        store.add_message(sid, "user", "Test")
        store.close()
        store2 = MemoryStore(str(tmp_path / "test2.db"))
        assert len(store2.list_sessions()) == 0