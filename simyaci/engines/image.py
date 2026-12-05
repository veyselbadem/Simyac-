"""Image engine with Z-Image-Turbo adapter."""

from __future__ import annotations

from typing import Optional

from ..core.adapter import ModelAdapter
from ..core.models import TaskResult


class ZImageAdapter:
    """Z-Image-Turbo: görsel üretim adapterı (mock/dummy mod)."""

    @staticmethod
    def generate_image(prompt: str, output_path) -> bool:
        """Minimal PNG başlığı yazar; mock modda başarılı döner."""
        try:
            with open(output_path, "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n")  # PNG magic bytes
            return True
        except Exception:
            return False


class ImageEngine:
    """Görsel üretim motoru."""

    @staticmethod
    def generate_image(prompt: str, output_path) -> bool:
        return ZImageAdapter.generate_image(prompt, output_path)