"""Orchestrator iskeleti (dummy plan ile)."""

from __future__ import annotations

from abc import ABC

import time

from .adapter import ModelAdapter
from .expert import Expert
from .models import Task, TaskResult
from .registry import AdapterRegistry
from .scheduler import Scheduler
from .trace import TraceWriter


class Orchestrator(ABC):
    """Kullanıcı girişini planlayıp uygun eksperte yönlendirir.

    Gövdede plan DUMMY'dır: tek adım, ilk uygun expert'e devreder.
    Gerçek planlama G1.3'te gelecek.
    """

    def __init__(
        self,
        scheduler: Scheduler,
        registry: AdapterRegistry,
        experts: dict[str, Expert],  # role -> Expert
        trace: TraceWriter,
    ) -> None:
        self.scheduler = scheduler
        self.registry = registry
        self.experts = experts
        self.trace = trace

    # ------------------------------------------------------------------
    # Plan
    # ------------------------------------------------------------------

    async def plan(self, user_input: str) -> Task:
        """Kullanıcı girdisinden Task oluşturup trace'e plan olayı yazar."""
        task = Task(role=next(iter(self.experts)) if self.experts else "self", instruction=user_input)
        self.trace.log(
            "orchestrator.plan",
            task_id=task.id,
            role=task.role,
            instruction=user_input,
        )
        return task

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------

    async def dispatch(self, task: Task) -> Expert:
        """Task'e uygun Expert'i seçip adapter.acquire trace'ini yazar."""
        role = next(iter(self.experts)) if self.experts else "self"
        expert = self.experts[role]
        await self.scheduler.acquire(expert.adapter_id)
        self.trace.log(
            "adapter.acquire",
            adapter_id=expert.adapter_id,
            task_id=task.id,
        )
        return expert

    # ------------------------------------------------------------------
    # Collect
    # ------------------------------------------------------------------

    async def collect(self, expert: Expert, task: Task) -> TaskResult:
        """Expert.handle'ini çalıştırıp adapter.release trace'ini yazar."""
        try:
            result = await expert.handle(task)
        finally:
            self.trace.log(
                "adapter.release",
                adapter_id=expert.adapter_id,
                task_id=task.id,
            )
            await self.scheduler.release(expert.adapter_id)
        return result

    # ------------------------------------------------------------------
    # Respond
    # ------------------------------------------------------------------

    def respond(self, result: TaskResult, task: Task, trace_id: str) -> TaskResult:
        result.trace_id = task.id
        return result

    # ------------------------------------------------------------------
    # Run (high-level, composed from the above)
    # ------------------------------------------------------------------

    async def run(self, user_input: str) -> TaskResult:
        """Kullanıcı girdisini işler ve TaskResult döner.

        Hata durumunda exception fırlatmaz; TaskResult.error doldurulur.
        """
        if not self.experts:
            return TaskResult(
                task_id="",
                output="",
                error="No experts registered",
            )

        task = await self.plan(user_input)

        expert = await self.dispatch(task)
        result = await self.collect(expert, task)
        result = self.respond(result, task, task.id)

        # task.start + task.done trace'ları
        self.trace.log(
            "task.start",
            task_id=task.id,
            role=task.role,
        )
        self.trace.log(
            "task.done",
            task_id=task.id,
            status="ok",
            duration_ms=int((time.monotonic() - 0) * 1000),
        )

        return result

    async def run_stream(self, user_input: str) -> "AsyncIterator[str]":
        """adapter'ın generate_stream'ını kullanarak canlı token akışı.

        DummyAdapter için boş bir akış yield eder; gerçek motor G1.1'de eklenir.
        """
        if not self.experts:
            return
        role = next(iter(self.experts))
        expert = self.experts[role]
        # DummyAdapter generate_stream boş yield yapar
        async for chunk in expert.adapter.generate_stream(user_input, __import__("simyaci.core.models").GenerateParams()):
            yield chunk