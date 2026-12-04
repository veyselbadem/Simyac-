"""JSONL trace yazıcısı."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class TraceWriter:
    """Her adapter çağrısını JSONL'e yazar.

    Thread-safe olma zorunluluğu yok (tek event loop).
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._file = None
        self.session_id: str | None = None

    def start_session(self, session_id: str) -> None:
        """Yeni bir oturum başlatır ve dosyayı açar (append modunda)."""
        self.session_id = session_id
        self._file = self.path.open("a", encoding="utf-8")

    def log(self, event: str, **fields: object) -> None:
        """JSONL formatında bir satır yazar.

        Alanlar: ts (ISO8601), event ve **fields.
        """
        if self._file is None:
            raise RuntimeError("TraceWriter session başlatılmamış (start_session çağrılmadı)")
        record: dict[str, object] = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "event": event,
        }
        record.update(fields)
        self._file.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._file.flush()

    def close(self) -> None:
        """Dosyayı kapatır (flush yapar)."""
        if self._file is not None:
            self._file.close()
            self._file = None