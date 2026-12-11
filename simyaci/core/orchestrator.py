"""Orchestrator: planlama, zamanlama, ekspert yurutumu ve canli akis."""

from __future__ import annotations

from abc import ABC
import time
from typing import AsyncIterator, Optional

from ..adapters.dummy import DummyAdapter
from .adapter import ModelAdapter
from .expert import Expert
from .models import GenerateParams, ModelConfig, Task, TaskResult
from .registry import AdapterRegistry
from .scheduler import Scheduler
from .trace import TraceWriter


class Orchestrator(ABC):
    """Kullanici girdisini planlayip uygun eksperte yonlendirir."""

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

    def _resolve_role(self, preferred_role: Optional[str] = None) -> str:
        if preferred_role and preferred_role in self.experts:
            return preferred_role
        if "self" in self.experts:
            return "self"
        return next(iter(self.experts)) if self.experts else "self"

    def _get_planner_adapter(self) -> object:
        """Planlayici icin uygun adaptoru dondurur."""
        if not self.registry:
            config = ModelConfig(name="self", engine="dummy", model_path="", role="self")
            return DummyAdapter(config, self.trace)  # type: ignore[call-overload]
        first_role = self._resolve_role()
        first_adapter_id = self.experts[first_role].adapter_id if first_role in self.experts else "orchestrator"
        if first_adapter_id not in getattr(self.registry, "_configs", {}):
            config = ModelConfig(name=first_adapter_id, engine="dummy", model_path="", role=first_adapter_id)
            return DummyAdapter(config, self.trace)  # type: ignore[call-overload]
        try:
            return self.registry.create_adapter(first_adapter_id, use_dummy=False)
        except Exception:
            return self.registry.create_adapter(first_adapter_id, use_dummy=True)

    async def plan(self, user_input: str, preferred_role: Optional[str] = None) -> Task:
        """Kullanici girdisinden Task olusturup planlayici sonucunu ve trace'i isler."""
        adapter = self._get_planner_adapter()
        selected_role = self._resolve_role(preferred_role)
        plan_meta: dict[str, object] = {}

        from simyaci.core.router import is_reflex_command
        if is_reflex_command(user_input):
            task = Task(role=selected_role, instruction=user_input)
            self.trace.log(
                "orchestrator.plan",
                task_id=task.id,
                role=task.role,
                instruction=user_input,
                mode="reflex",
            )
            return task

        if self.planner:
            try:
                plan_out = await self.planner(adapter, user_input)
                if isinstance(plan_out, dict):
                    candidate_role = plan_out.get("role")
                    if isinstance(candidate_role, str) and candidate_role in self.experts:
                        selected_role = candidate_role
                    if isinstance(plan_out.get("instruction"), str) and plan_out["instruction"].strip():
                        user_input = plan_out["instruction"].strip()
                    plan_meta = {k: v for k, v in plan_out.items() if k not in {"role", "instruction"}}
                elif isinstance(plan_out, str) and plan_out.strip():
                    user_input = plan_out.strip()
            except Exception as exc:
                self.trace.log(
                    "orchestrator.plan_fallback",
                    error=str(exc)[:160],
                    role=selected_role,
                )

        task = Task(role=selected_role, instruction=user_input)
        if hasattr(task, "metadata") and isinstance(task.metadata, dict):
            task.metadata.update(plan_meta)
        self.trace.log(
            "orchestrator.plan",
            task_id=task.id,
            role=task.role,
            instruction=user_input,
        )
        return task

    async def dispatch(self, task: Task) -> Expert:
        """Task'e uygun Expert'i secip adapter.acquire trace'ini yazar."""
        role = self._resolve_role(getattr(task, "role", None))
        expert = self.experts[role]
        await self.scheduler.acquire(expert.adapter_id)
        self.trace.log(
            "adapter.acquire",
            adapter_id=expert.adapter_id,
            task_id=task.id,
        )
        return expert

    async def collect(self, expert: Expert, task: Task) -> TaskResult:
        """Expert.handle'ini calistirip adapter.release trace'ini yazar."""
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

    def respond(self, result: TaskResult, task: Task, trace_id: str) -> TaskResult:
        result.trace_id = trace_id
        if not result.task_id:
            result.task_id = task.id
        return result

    async def run(self, user_input: str, preferred_role: Optional[str] = None) -> TaskResult:
        """Kullanici girdisini isler ve TaskResult doner."""
        from simyaci.core.router import is_reflex_command, execute_reflex_command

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

        started_at = time.monotonic()
        task = await self.plan(user_input, preferred_role=preferred_role)
        self.trace.log(
            "task.start",
            task_id=task.id,
            role=task.role,
        )

        expert = await self.dispatch(task)
        result = await self.collect(expert, task)
        result = self.respond(result, task, task.id)

        duration_ms = max(0, int((time.monotonic() - started_at) * 1000))
        self.trace.log(
            "task.done",
            task_id=task.id,
            status="ok" if not getattr(result, "error", None) else "error",
            duration_ms=duration_ms,
        )
        return result

    async def run_stream(
        self,
        user_input: str,
        history: Optional[list[dict]] = None,
        preferred_role: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """Gecmis mesajlari baglama ekleyerek adapter.generate_stream ile canli akis uretir."""
        if not self.experts:
            return

        started_at = time.monotonic()
        role = self._resolve_role(preferred_role)
        expert = self.experts[role]

        history_lines: list[str] = []
        if history:
            for item in history[-10:]:
                if not isinstance(item, dict):
                    continue
                h_role = str(item.get("role", "user")).strip()
                h_content = str(item.get("content", "")).strip()
                if h_content:
                    history_lines.append(f"{h_role}: {h_content}")

        prompt_text = (
            "Onceki konusma gecmisi:\n"
            + "\n".join(history_lines)
            + f"\n\nKullanici: {user_input}"
            if history_lines
            else user_input
        )

        params = GenerateParams()
        if hasattr(params, "messages") and history:
            try:
                setattr(params, "messages", history)
            except Exception:
                pass

        self.trace.log("task.start", task_id=f"stream-{int(started_at * 1000)}", role=role)
        try:
            async for chunk in expert.adapter.generate_stream(prompt_text, params):
                yield chunk
        finally:
            duration_ms = max(0, int((time.monotonic() - started_at) * 1000))
            self.trace.log(
                "task.done",
                task_id=f"stream-{int(started_at * 1000)}",
                status="ok",
                duration_ms=duration_ms,
            )