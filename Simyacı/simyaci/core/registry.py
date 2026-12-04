"""AdapterRegistry - TOML'dan ModelConfig yükler, adapter instance'larını tutar."""

from __future__ import annotations

import tomllib
from pathlib import Path

from .adapter import ModelAdapter
from .models import ModelConfig
from .trace import TraceWriter


class AdapterRegistry:
    """Adaptör kayıt defteri.

    Bu görevde adapter'ları FABRİKA ile yaratmaz; sadece ModelConfig okur
    ve register() ile dışarıdan verilen adapter instance'larını tutar.
    """

    def __init__(self, trace: TraceWriter) -> None:
        self._trace = trace
        self._adapters: dict[str, ModelAdapter] = {}
        self._configs: dict[str, ModelConfig] = {}

    @classmethod
    def from_toml(cls, path: Path, trace: TraceWriter) -> "AdapterRegistry":
        """TOML dosyasından ModelConfig'leri okur (adapter instance'ı yok)."""
        registry = cls(trace)
        with path.open("rb") as f:
            data = tomllib.load(f)

        adapters_section = data.get("adapters", {})
        for adapter_id, section in adapters_section.items():
            config = ModelConfig(**section)
            registry._configs[adapter_id] = config
        return registry

    def register(self, adapter: ModelAdapter) -> None:
        """Adapter instance'ını kaydeder (adapter_id = config.name)."""
        adapter_id = adapter.config.name
        self._adapters[adapter_id] = adapter
        self._trace.log("adapter.register", adapter_id=adapter_id, name=adapter.config.name)

    def unregister(self, adapter_id: str) -> None:
        """Adapter'ı kaydından kaldırır."""
        if adapter_id not in self._adapters:
            raise KeyError(f"Adapter not found: {adapter_id}")
        del self._adapters[adapter_id]
        self._trace.log("adapter.unregister", adapter_id=adapter_id)

    def get(self, adapter_id: str) -> ModelAdapter:
        """Kaydedilmiş adapter'ı döner; yoksa KeyError."""
        if adapter_id not in self._adapters:
            raise KeyError(f"Adapter not found: {adapter_id}")
        return self._adapters[adapter_id]

    def list_ids(self) -> list[str]:
        """Kayıtlı adapter id'lerini döner."""
        return list(self._adapters.keys())

    def get_config(self, adapter_id: str) -> ModelConfig:
        """Kayıtlı ModelConfig'i döner; yoksa KeyError."""
        if adapter_id not in self._configs:
            raise KeyError(f"Config not found: {adapter_id}")
        return self._configs[adapter_id]