import sqlite3
import os

os.makedirs("c:\\Simyaci\\simyaci\\memory", exist_ok=True)

f = open("c:\\Simyaci\\simyaci\\memory\\store.py", "w", encoding="utf-8")
f.write("""from __future__ import annotations

import sqlite3
from pathlib import Path


class MemoryStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._init_tables()

    def _init_tables(self) -> None:
        with self._conn:
            self._conn.execute(
                """>>>CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT "",
                    created_at TEXT NOT NULL DEFAULT (strftime('%s', 'now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%s', 'now'))
                )<<<
            )
            self._conn.execute(
                """>>>CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%s', 'now')),
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                )<<<
            )
            self._conn.execute(
                """>>>CREATE TABLE IF NOT EXISTS memories (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%s', 'now'))
                )<<<
            )"""
            )

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "MemoryStore":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
        return None

    def create_session(self, title: str = "") -> str:
        import uuid
        session_id = str(uuid.uuid4())
        with self._conn:
            self._conn.execute(
                "INSERT INTO sessions (session_id, title, created_at, updated_at) VALUES (?, ?, strftime('%s', 'now'), strftime('%s', 'now'))",
                (session_id, title),
            )
        return session_id

    def list_sessions(self) -> list[dict]:
        cur = self._conn.execute(
            "SELECT session_id, title, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
        )
        return [
            {"session_id": row[0], "title": row[1], "created_at": row[2], "updated_at": row[3]}
            for row in cur.fetchall()
        ]

    def add_message(self, session_id: str, role: str, content: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
                (session_id, role, content),
            )
            self._conn.execute(
                "UPDATE sessions SET updated_at = strftime('%s', 'now') WHERE session_id = ?",
                (session_id,),
            )

    def get_messages(self, session_id: str, limit: int = 20) -> list[dict]:
        cur = self._conn.execute(
            "SELECT role, content FROM messages WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
            (session_id, limit),
        )
        return [{"role": row[0], "content": row[1]} for row in cur.fetchall()]

    def delete_session(self, session_id: str) -> bool:
        with self._conn:
            cur = self._conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
        return cur.rowcount > 0
""")
f.close()
print("Done")