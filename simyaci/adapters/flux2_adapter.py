from __future__ import annotations

import gc
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


@dataclass
class ImageGenerationResult:
    image_path: str
    prompt: str
    seed: int
    steps: int
    width: int
    height: int
    elapsed_s: float
    backend: str


class Flux2KleinAdapter:
    """RTX 5060 (8 GB VRAM / 24 GB RAM) uyumlu FLUX.2 [klein] 4B Diffusers adaptoru."""

    def __init__(
        self,
        model_path: str | Path = "models/flux2-klein-fp8",
        output_dir: str | Path = "outputs/images",
        device: str = "cuda",
        use_dummy: bool = False,
    ) -> None:
        self.model_path = Path(model_path)
        self.output_dir = Path(output_dir)
        self.device = device
        self.use_dummy = use_dummy
        self._pipe: Any = None

    @property
    def is_loaded(self) -> bool:
        return self._pipe is not None

    def load(self) -> None:
        """Modeli lazy olarak yukler ve 8 GB VRAM icin CPU offload acar."""
        if self.use_dummy or self._pipe is not None:
            return

        if not self.model_path.exists():
            raise FileNotFoundError(f"FLUX.2 model klasoru bulunamadi: {self.model_path}")

        import torch

        try:
            from diffusers import Flux2KleinPipeline as PipelineCls
        except ImportError:
            from diffusers import DiffusionPipeline as PipelineCls

        dtype = torch.bfloat16 if torch.cuda.is_available() else torch.float32
        pipe = PipelineCls.from_pretrained(
            str(self.model_path),
            torch_dtype=dtype,
            local_files_only=True,
        )

        if torch.cuda.is_available() and self.device.startswith("cuda"):
            pipe.enable_model_cpu_offload()
            if hasattr(pipe, "vae"):
                if hasattr(pipe.vae, "enable_slicing"):
                    pipe.vae.enable_slicing()
                if hasattr(pipe.vae, "enable_tiling"):
                    pipe.vae.enable_tiling()
        else:
            pipe.to("cpu")

        self._pipe = pipe

    def generate(
        self,
        prompt: str,
        width: int = 1024,
        height: int = 1024,
        num_inference_steps: int = 4,
        guidance_scale: float = 1.0,
        seed: Optional[int] = None,
    ) -> ImageGenerationResult:
        """Verilen istemden PNG gorsel uretir ve dosya yolunu dondurur."""
        t0 = time.perf_counter()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        actual_seed = seed if seed is not None else int(uuid.uuid4().int % (2**31 - 1))
        out_path = self.output_dir / f"flux2_{uuid.uuid4().hex[:10]}.png"

        if self.use_dummy:
            from PIL import Image

            img = Image.new("RGB", (min(width, 64), min(height, 64)), color=(32, 48, 64))
            img.save(out_path, format="PNG")
            return ImageGenerationResult(
                image_path=str(out_path),
                prompt=prompt,
                seed=actual_seed,
                steps=num_inference_steps,
                width=width,
                height=height,
                elapsed_s=round(time.perf_counter() - t0, 4),
                backend="dummy",
            )

        if self._pipe is None:
            self.load()

        import torch

        generator = torch.Generator(device="cpu").manual_seed(actual_seed)

        result = self._pipe(
            prompt=prompt,
            width=width,
            height=height,
            num_inference_steps=num_inference_steps,
            guidance_scale=guidance_scale,
            generator=generator,
        )
        image = result.images[0]
        image.save(out_path, format="PNG")

        if torch.cuda.is_available():
            torch.cuda.empty_cache()

        return ImageGenerationResult(
            image_path=str(out_path),
            prompt=prompt,
            seed=actual_seed,
            steps=num_inference_steps,
            width=width,
            height=height,
            elapsed_s=round(time.perf_counter() - t0, 4),
            backend="diffusers-flux2-klein",
        )

    def unload(self) -> None:
        """VRAM'i tamamen bosaltir (Qwen3.5-9B gecisi oncesi)."""
        if self._pipe is not None:
            del self._pipe
            self._pipe = None

        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.ipc_collect()
        except ImportError:
            pass
