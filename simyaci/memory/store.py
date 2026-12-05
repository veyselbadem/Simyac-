"""MemoryStore: sqlite3 ile sessions, messages ve memories yönetimi."""

from __future__ import annotations

import sqlite3
from pathlib import Path


class MemoryStore:
    """MemoryStore: sqlite3 ile sessions, messages ve memories yönetimi."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._init_tables()

    def _init_tables(self) -> None:
        with self._conn:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (strftime('%s', 'now'))
                )"""
            )
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%s', 'now')),
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                )"""
            )
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS memories (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%s', 'now'))
                )"""
            )

    def close(self) -> None:
        """Bağlantıyı kapat ve kaynakları serbest bırak."""
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return None

    def create_session(self, title: str = "") -> str:
        """Yeni bir oturum oluşturur ve oturum kimliği döndürür."""
        import uuid
        session_id = str(uuid.uuid4())
        with self._conn:
            self._conn.execute(
                "INSERT INTO sessions (session_id, title) VALUES (?, ?)",
                (session_id, title),
            )
        return session_id

    def add_message(self, session_id: str, role: str, content: str) -> None:
        """Bir mesajı oturuma ekler."""
        with self._conn:
            self._conn.execute(
                "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
                (session_id, role, content),
            )

    def get_messages(self, session_id: str) -> list[dict]:
        """Bir oturumun tüm mesajlarını döndürür."""
        cur = self._conn.execute(
            "SELECT role, content FROM messages WHERE session_id = ? ORDER BY created_at",
            (session_id,),
        )
        return [{"role": row[0], "content": row[1]} for row in cur.fetchall()]

    def save_memory(self, key: str, value: str) -> None:
        """Bir bellek kaydı kaydeder."""
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO memories (key, value) VALUES (?, ?)",
                (key, value),
            )

    def search_memory(self, query: str) -> list[dict]:
        """Bellekiiki kayıtları arar (basit LIKE arama)."""
        cur = self._conn.execute(
            "SELECT key, value FROM memories WHERE value LIKE ?",
            (f"%{query}%",),
        )
        return [{"key": row[0], "value": row[1]} for row in cur.fetchall()]