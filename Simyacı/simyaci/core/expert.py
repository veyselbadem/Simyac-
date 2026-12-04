"""Expert soyut sınıfı."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .adapter import ModelAdapter
from .models import Task, TaskResult


class Expert(ABC):
    """Bir rolü sarmalayan uzman arayüzü.

    Prompt ve parametreleri bilir; gerçek üretimi adaptor aracılığıyla yapar.
    ``adapter_id`` ve ``role`` __init__'de zorunludur.
    """

    def __init__(self, adapter_id: str, role: str, adapter: ModelAdapter) -> None:
        self.adapter_id = adapter_id
        self.role = role
        self.adapter = adapter

    @abstractmethod
    async def handle(self, task: Task) -> TaskResult:
        """Bir görevi işler ve TaskResult döner."""