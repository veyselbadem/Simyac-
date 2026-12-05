import sqlite3
from pathlib import Path

class LocalRAGStore:
    def __init__(self, db_path: str | Path = ":memory:"):
        self.conn = sqlite3.connect(str(db_path))
        self.conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(doc_id, source, content)"
        )
        self.conn.commit()

    def index_document(self, doc_id: str, source: str, chunks: list[str]) -> int:
        rows = [(doc_id, source, c) for c in chunks if c.strip()]
        self.conn.executemany(
            "INSERT INTO documents_fts(doc_id, source, content) VALUES (?, ?, ?)", rows
        )
        self.conn.commit()
        return len(rows)

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        cur = self.conn.execute(
            "SELECT doc_id, source, content, bm25(documents_fts) AS score "
            "FROM documents_fts WHERE documents_fts MATCH ? ORDER BY score LIMIT ?",
            (query, top_k),
        )
        return [
            {"doc_id": r[0], "source": r[1], "content": r[2], "score": r[3]}
            for r in cur.fetchall()
        ]

    def close(self) -> None:
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
