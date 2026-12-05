"""GenerateImageTool: görsel üretim aracı."""

from __future__ import annotations

import os

from ..tools.base import ToolResult
from ..engines.image import ImageEngine


class GenerateImageTool:
    """GenerateImageTool: prompt alıp görsel üreten araç."""

    def __init__(self) -> None:
        self.engine = ImageEngine()

    async def execute(self, prompt: str) -> ToolResult:
        # outputs/images/ klasörünü oluştur
        output_dir = "outputs/images"
        os.makedirs(output_dir, exist_ok=True)

        # Benzersiz dosya adı
        import uuid
        filename = f"{uuid.uuid4().hex}.png"
        output_path = os.path.join(output_dir, filename)

        # Görsel üret
        success = self.engine.generate_image(prompt, output_path)

        if success:
            return ToolResult(ok=True, output=output_path)
        else:
            return ToolResult(ok=False, error="Görsel üretilemedi")