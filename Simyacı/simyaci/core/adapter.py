"""ModelAdapter soyut sınıfı."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import AsyncIterator

from .models import GenerateParams, GenerateResult
from .trace import TraceWriter


class ModelAdapter(ABC):
    """Bir dil modelini sarmalayan adaptör arayüzü.

    Bu sınıf motorla doğrudan konuşur (llama-cpp-python gibi).
    ``config`` ve ``trace`` __init__'de zorunludur; subclass'ta
    ``super().__init__(config, trace)`` çağrılmazsa AttributeError
    alınabilir.
    """

    def __init__(self, config: object, trace: TraceWriter) -> None:
        self.config = config
        self.trace = trace

    @abstractmethod
    async def load(self) -> None:
        """Modeli belleğe yükler."""

    @abstractmethod
    async def unload(self) -> None:
        """Modeli bellekten kaldırır."""

    @abstractmethod
    async def generate(self, prompt: str, params: GenerateParams) -> GenerateResult:
        """Tek seferde tamamıyla yanıt üretir."""

    @abstractmethod
    async def generate_stream(
        self, prompt: str, params: GenerateParams
    ) -> AsyncIterator[str]:
        """Token parçalarını yield eder. generate() ile aynı motoru kullanır."""

    @abstractmethod
    def is_loaded(self) -> bool:
        """Model yüklü mü? (boolean)"""