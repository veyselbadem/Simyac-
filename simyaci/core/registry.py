"""AdapterRegistry - TOML'dan ModelConfig yükler, adapter instance'larını tutar ve fabrika metodu sağlar."""

from __future__ import annotations

import tomllib
from pathlib import Path

from ..adapters.dummy import DummyAdapter
from ..adapters.llama_server import LlamaServerAdapter
from .adapter import ModelAdapter
from .models import ModelConfig
from .trace import TraceWriter


class AdapterRegistry:
    """Adaptör kayıt defteri.

    ModelConfig okur, register() ile dışarıdan verilen adapter instance'larını
    tutar ve create_adapter() ile ModelConfig'e göre yeni adapter üretir.
    """

    def __init__(self, trace: TraceWriter) -> None:
        self._trace = trace
        self._adapters: dict[str, ModelAdapter] = {}
        self._configs: dict[str, ModelConfig] = {}

    @classmethod
    def from_toml(cls, path: Path, trace: TraceWriter) -> "AdapterRegistry":
        """TOML dosyasından ModelConfig'leri okur (adapter instance'ı yok).

        Hem yeni [models.*] şemasını hem de geriye dönük [adapters.*] şemasını
        destekler. [models.*] bölümlerinde 'name' alanı eksikse section key'i
        (adapter_id) name olarak kullanılır.
        """
        registry = cls(trace)
        with path.open("rb") as f:
            data = tomllib.load(f)

        models_section = data.get("models", {})
        adapters_section = data.get("adapters", {})

        # Önce modelleri, sonra adapter'ları ekle (adapter'lar üstüne yazar).
        for adapter_id, section in {**models_section, **adapters_section}.items():
            config_data = dict(section)
            config_data.setdefault("name", adapter_id)
            config = ModelConfig(**config_data)
            registry._configs[adapter_id] = config
        return registry

    def create_adapter(
        self,
        adapter_id: str,
        use_dummy: bool = False,
        trace: TraceWriter | None = None,
    ) -> ModelAdapter:
        """ModelConfig'e göre uygun adaptörü üretir.

        - use_dummy=True veya engine == "dummy" -> DummyAdapter
        - engine == "llamacpp" veya base_url tanımlı -> LlamaServerAdapter
        """
        t = trace or self._trace
        config = self.get_config(adapter_id)

        if use_dummy or config.engine == "dummy":
            adapter = DummyAdapter(config, t, response=f"dummy:{adapter_id}")
        elif config.engine == "llamacpp":
            adapter = LlamaServerAdapter(config, t)
        else:
            raise ValueError(
                f"Bilinmeyen engine '{config.engine}' (adapter: {adapter_id})"
            )

        self.register(adapter)
        return adapter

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