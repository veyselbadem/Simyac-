"""DummyExpert - test ve geliştirme için no-op uzman."""

from __future__ import annotations

from ..core.adapter import ModelAdapter
from ..core.expert import Expert
from ..core.models import GenerateParams, Task, TaskResult


class DummyExpert(Expert):
    """adapter.generate() çağırır, sonucu TaskResult olarak döner."""

    async def handle(self, task: Task) -> TaskResult:
        result = await self.adapter.generate(task.instruction, GenerateParams())
        return TaskResult(
            task_id=task.id,
            output=result.text,
        )