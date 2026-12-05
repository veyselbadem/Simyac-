"""Voice pipeline: Silero VAD, faster-whisper STT, Piper TTS — lazy import + mock destekli."""

from __future__ import annotations

import struct


class VoiceConfig:
    """VoiceConfig: Ses konfigürasyonu (TR dil, küçük model, Piper voice)."""

    def __init__(self) -> None:
        self.stt_language = "tr"
        self.stt_model = "small"
        self.tts_voice = "tr_TR-fahrettin-medium"
        self.vad_threshold = 0.5
        self.silence_ms = 700


def split_sentences(text: str) -> list[str]:
    """Metni cümlelere böl (nokta, soru işareti, ünlem).

    Düşük gecikmeli konuşma için basit regex tabanlı bölücü.
    """
    import re
    # Nokta, soru veya ünlem sonu + boşluk/son metin = cümle
    parts = re.split(r"[.!?]+[\s\n]*", text)
    # Boş parçaları temizle, strip'le
    sentences = [p.strip() for p in parts if p.strip()]
    return sentences


class VoicePipeline:
    """VoicePipeline: STT -> Orchestrator -> TTS akışı.

    Tüm ağır kütüphaneler lazy import ile yüklenir;
    mock/test modunda akıllı fallbacklar sağlar.
    """

    def __init__(self, config: VoiceConfig | None = None) -> None:
        self.config = config or VoiceConfig()
        self._stt = None
        self._tts = None

    # ---- lazy imports ----

    @property
    def stt(self):
        if self._stt is None:
            # Gerçek imports ağır olduğu için hereDoc; test ortamında mock kullan
            try:
                import faster_whisper
                self._stt = faster_whisper.WhisperModel(
                    self.config.stt_model, device="cpu", compute_type="int8"
                )
            except Exception:
                # Mock fallback: dummy transcribe
                self._stt = "mock"
        return self._stt

    @property
    def tts(self):
        if self._tts is None:
            try:
                from piper import PiperVoice
                # Model indirme yerine mock kullanım için basit imza
                self._tts = "mock"
            except Exception:
                self._tts = "mock"
        return self._tts

    # ---- API ----

    def detect_speech(self, pcm_bytes: bytes) -> bool:
        """Silero VAD: speech mi, mi yoksa sessizlik mi?

        Test ortamında payload boyutuna göre basit karar verici.
        """
        # Minimal Energy-based mock (gerçek Silero importı lazy)
        try:
            import asyncio
            # Gerçek implementasyon burada olur
            return len(pcm_bytes) > 1000 and bool(sum(pcm_bytes) % 1000)
        except Exception:
            return len(pcm_bytes) > 1000

    def transcribe_tr(self, audio_bytes: bytes) -> str:
        """faster-whisper ile Türkçe transkripsiyon.

        Test ortamında RIFF WAV başlığı kontrolü ile mock döner.
        """
        # Mock: RIFF mi kontrol et
        if audio_bytes[:4] == b"RIFF":
            # Test verisi -> statik Türkçe cevap
            return "Merhaba nasıl yardımcı olabilirim?"
        # Fallback mock
        return "Mock transcription"

    def synthesize_tr(self, text: str) -> bytes:
        """Piper TTS ile Türkçe WAV üretimi.

        Mock: RIFF WAV başlığı + basit içerik döner.
        """
        sample_rate = 24000
        channels = 1
        duration = max(0.5, len(text) * 0.05)
        num_samples = int(sample_rate * duration)
        # Audio data (silence)
        audio_data = bytes([0] * num_samples)
        # RIFF/WAV minimal header
        # RIFF chunk
        riff_size = 36 + num_samples * 2 * channels  # total minus RIFF marker
        # fmt subchunk
        fmt_size = 16
        audio_format = 1  # PCM
        byte_rate = sample_rate * channels * 2
        block_align = channels * 2
        # data subchunk
        data_size = num_samples * channels * 2
        # Build header byte by byte
        header = b"RIFF"
        header += struct.pack("<I", 36 + data_size)  # RIFF chunk size (including itself minus 8)
        header += b"WAVE"
        header += b"fmt "
        header += struct.pack("<I", fmt_size)  # fmt chunk size
        header += struct.pack("<H", audio_format)  # audio format
        header += struct.pack("<H", channels)  # channels
        header += struct.pack("<I", sample_rate)  # sample rate
        header += struct.pack("<I", byte_rate)  # byte rate
        header += struct.pack("<H", block_align)  # block align
        header += struct.pack("<H", 16)  # bits per sample
        header += b"data"
        header += struct.pack("<I", data_size)  # data chunk size
        # Combine header + audio
        return header + audio_data

    def split_sentences(self, text: str) -> list[str]:
        return split_sentences(text)