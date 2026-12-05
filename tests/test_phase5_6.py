"""Phase 5 & 6 testleri: Görsel üretim ve SQLite hafıza store."""

from __future__ import annotations

import json
import pytest
from pathlib import Path

from simyaci.engines.image import ZImageAdapter, ImageEngine
from simyaci.tools.image_tool import GenerateImageTool
from simyaci.memory.store import MemoryStore


def test_zimageadapter_png_yazma() -> None:
    """ZImageAdapter mock PNG başlık yazma testi."""
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        output_path = f.name
    try:
        result = ZImageAdapter.generate_image("test prompt", output_path)
        assert result is True
        # Dosya PNG başlığı içeriyorsa başarılı sayılıyor
        with open(output_path, "rb") as f:
            header = f.read(8)
        assert header == b"\x89PNG\r\n\x1a\n"
    finally:
        Path(output_path).unlink(missing_ok=True)


import pytest
@pytest.mark.asyncio
async def test_generate_image_tool() -> None:
    """GenerateImageTool testi."""
    tool = GenerateImageTool()
    result = await tool.execute("test prompt")
    assert result.ok is True
    assert Path(result.output).suffix == ".png"
    # Dosya oluşturuldu ve PNG başlığı var
    assert Path(result.output).exists()


def test_memory_store(create_test_db) -> None:
    """MemoryStore testi."""
    store = create_test_db
    # Oturum oluştur
    session_id = store.create_session(title="Test Oturumu")
    # Mesaj ekle
    store.add_message(session_id, "user", "Merhaba!")
    store.add_message(session_id, "assistant", "Selam!")
    # Mesajları getir
    messages = store.get_messages(session_id)
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "Merhaba!"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["content"] == "Selam!"
    # Bellek kaydet ve ara
    store.save_memory("test_key", "test_deger")
    results = store.search_memory("test")
    assert len(results) == 1
    assert results[0]["key"] == "test_key"
    assert results[0]["value"] == "test_deger"


@pytest.fixture
def create_test_db() -> MemoryStore:
    """Test için geçici bir veritabanı oluşturma fixtures."""
    import tempfile
    db_path = Path(tempfile.mkdtemp()) / "test.db"
    store = MemoryStore(str(db_path))
    yield store
    # Temizlik - bağlantıyı kapat önce
    store.close()
    import os
    Path(str(db_path)).unlink(missing_ok=True)