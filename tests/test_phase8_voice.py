"""Phase 8 testleri: Ses pipeline + WebSocket + barge_in."""

import pytest
from pathlib import Path


def test_voice_config():
    """VoiceConfig alanları test edilir."""
    from simyaci.voice.pipeline import VoiceConfig
    cfg = VoiceConfig()
    assert cfg.stt_language == "tr"
    assert cfg.stt_model == "small"
    assert cfg.tts_voice == "tr_TR-fahrettin-medium"
    assert cfg.vad_threshold == 0.5
    assert cfg.silence_ms == 700


def test_split_sentences():
    """split_sentences Türkçe cümle bölme testi."""
    from simyaci.voice.pipeline import split_sentences

    # Basit cümle testi
    text = "Merhaba nasılsın? İyi bir gün geçiriyorum."
    sentences = split_sentences(text)
    assert len(sentences) >= 1
    assert any("Merhaba" in s for s in sentences)

    # Çok cümelli metin
    text2 = "Hoş geldiniz. Bu bir test. Teşekkürler!"
    sentences2 = split_sentences(text2)
    assert len(sentences2) >= 2


def test_pipeline_mock_transcribe():
    """VoicePipeline.transcribe_tr mock modunda RIFF WAV başlığıyla test edilir."""
    from simyaci.voice.pipeline import VoicePipeline

    pipe = VoicePipeline()
    # RIFF WAV başlığıyla mock veri
    wav_header = b"RIFF" + b"\x00" * 8 + b"WAVE"
    result = pipe.transcribe_tr(wav_header)
    assert isinstance(result, str)
    assert len(result) > 0


def test_pipeline_mock_synthesize():
    """VoicePipeline.synthesize_tr mock modunda RIFF WAV başlığı üretir."""
    from simyaci.voice.pipeline import VoicePipeline

    pipe = VoicePipeline()
    wav_bytes = pipe.synthesize_tr("Merhaba")
    assert isinstance(wav_bytes, bytes)
    assert wav_bytes[:4] == b"RIFF"
    assert b"data" in wav_bytes  # data chunk olmalı


# WebSocket testi - fastapi mevcutsa çalıştırılır
import sys
_HAS_FASTAPI = sys.modules.get("fastapi") is not None


def test_voice_websocket_barge_in():
    """FastAPI TestClient ile /ws/voice WebSocket ve barge_in (söz kesme) testi.

    fastapi kütüphanesi yoksa atlanır (mock ortamı).
    """
    if not _HAS_FASTAPI:
        pytest.skip("fastapi not installed, skipping WebSocket test")
    from fastapi.testclient import TestClient
    from simyaci.web.server import app

    client = TestClient(app)
    # WebSocket bağlantısı aç
    with client.websocket_connect("/ws/voice") as ws:
        # Ses paketi gönder (mock RIFF)
        ws.send_bytes(b"RIFF" + b"\x00" * 44)
        # Yanıt bekle
        msg = ws.receive_text()
        assert msg is not None
        # Barge in testi: söz kesme mesajı
        ws.send_json({"type": "barge_in"})
        # Kesilme yanıtı al
        response = ws.receive_json()
        assert response.get("type") == "interrupted"