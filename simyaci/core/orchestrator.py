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
from typing import Optional

from ..adapters.dummy import DummyAdapter
from .models import ModelConfig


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
        planner: Optional[object] = None,
    ) -> None:
        self.scheduler = scheduler
        self.registry = registry
        self.experts = experts
        self.trace = trace
        self.planner = planner

    # ------------------------------------------------------------------
    # Plan
    # ------------------------------------------------------------------

    def _get_planner_adapter(self) -> object:
        """Get planner adapter, using DummyAdapter if registry is empty.
        
        Note: When registry is not empty, returns the registry's created adapter
        since the planner needs a ModelAdapter instance.
        """
        if not self.registry:
            config = ModelConfig(name="self", engine="dummy", model_path="", role="self")
            return DummyAdapter(config, self.trace)  # type: ignore[call-overload]
        # Registry varsa create_adapter ile ModelAdapter döndür
        first_role = next(iter(self.experts)) if self.experts else "self"
        first_adapter_id = self.experts[first_role].adapter_id if first_role in self.experts else "orchestrator"
        if first_adapter_id not in self.registry._configs:
            config = ModelConfig(name=first_adapter_id, engine="dummy", model_path="", role=first_adapter_id)
            return DummyAdapter(config, self.trace)  # type: ignore[call-overload]
        return self.registry.create_adapter(first_adapter_id, use_dummy=True)

    async def plan(self, user_input: str) -> Task:
        """Kullanıcı girdisinden Task oluşturup trace'e plan olayı yazar."""
        adapter = self._get_planner_adapter()
        
        # Reflex kontrolü - reflex komut ise planner'ı atla
        from simyaci.core.router import is_reflex_command, execute_reflex_command
        if is_reflex_command(user_input):
            result = execute_reflex_command(user_input)
            task = Task(role=next(iter(self.experts)) if self.experts else "self", instruction=user_input)
            self.trace.log(
                "orchestrator.plan",
                task_id=task.id,
                role=task.role,
                instruction=user_input,
            )
            return task
        
        # Planner varsa çağr (adapter None olabilir, planner kendi adapter'ini kullanır)
        if self.planner:
            try:
                await self.planner(adapter, user_input)
            except Exception:
                # Planner hatası durumunda güvenli şekilde devam et
                pass
        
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
        from simyaci.core.router import is_reflex_command, execute_reflex_command
        
        # Reflex fast-path: reflex komutları LLM'ye gitmeden direkt handled
        if is_reflex_command(user_input):
            result_text = execute_reflex_command(user_input)
            return TaskResult(
                task_id="",
                output=result_text,
                error=None,
            )
        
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