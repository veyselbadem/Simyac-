"""Scheduler soyut sınıfı, DummyScheduler ve VRAMScheduler implementasyonu."""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod

from .registry import AdapterRegistry
from .trace import TraceWriter


class Scheduler(ABC):
    @abstractmethod
    async def acquire(self, adapter_id: str) -> None:
        ...

    @abstractmethod
    async def release(self, adapter_id: str) -> None:
        ...

    @abstractmethod
    def active_id(self) -> str | None:
        ...


class DummyScheduler(Scheduler):
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._active: str | None = None

    async def acquire(self, adapter_id: str) -> None:
        await self._lock.acquire()
        self._active = adapter_id

    async def release(self, adapter_id: str) -> None:
        if self._active == adapter_id:
            self._active = None
        self._lock.release()

    def active_id(self) -> str | None:
        return self._active


class VRAMScheduler(Scheduler):
    def __init__(
        self,
        registry: AdapterRegistry,
        trace: TraceWriter,
        idle_timeout_s: float = 60.0,
        monitor_interval_s: float = 5.0,
    ) -> None:
        self._registry = registry
        self._trace = trace
        self.idle_timeout_s = idle_timeout_s
        self.monitor_interval_s = monitor_interval_s

        self._cond = asyncio.Condition()
        self._active_id: str | None = None
        self._refcount = 0
        self._busy = False
        self._idle_since: float | None = None
        self._monitor_task: asyncio.Task | None = None
        self._shutdown = False

    async def acquire(self, adapter_id: str) -> None:
        start = time.monotonic()
        async with self._cond:
            if self._shutdown:
                raise RuntimeError("scheduler is shut down")
            if self._active_id == adapter_id:
                self._refcount += 1
                waited_ms = (time.monotonic() - start) * 1000
                self._trace.log(
                    "scheduler.acquire",
                    adapter_id=adapter_id,
                    waited_ms=waited_ms,
                    refcount=self._refcount,
                )
                return
            while self._busy:
                await self._cond.wait()
            new_adapter = self._registry.get(adapter_id)
            new_device = getattr(new_adapter.config, "device", "gpu")
            # Determine if we should unload the currently active adapter.
            # We keep a CPU model resident; only swap GPU models.
            if self._active_id is not None:
                old_adapter = self._registry.get(self._active_id)
                old_device = getattr(old_adapter.config, "device", "gpu")
                # Skip unloading when switching from CPU to GPU (CPU stays resident)
                if not (new_device == "gpu" and old_device == "cpu"):
                    await old_adapter.unload()
                    self._trace.log("adapter.unload", adapter_id=self._active_id)
                    self._trace.log(
                        "adapter.swap",
                        **{"from": self._active_id, "to": adapter_id, "reason": "acquire"},
                    )
            # Load the new adapter
            try:
                await new_adapter.load()
            except Exception as exc:
                self._active_id = None
                self._refcount = 0
                self._busy = False
                self._cond.notify_all()
                self._trace.log(
                    "scheduler.load_error",
                    adapter_id=adapter_id,
                    error=str(exc),
                )
                raise
            self._active_id = adapter_id
            self._refcount = 1
            self._busy = False
            self._idle_since = None
            self._trace.log(
                "adapter.load",
                adapter_id=adapter_id,
                model=new_adapter.config.model_path,
            )
            waited_ms = (time.monotonic() - start) * 1000
            self._trace.log(
                "scheduler.acquire",
                adapter_id=adapter_id,
                waited_ms=waited_ms,
                refcount=self._refcount,
            )
        if self._monitor_task is None or self._monitor_task.done():
            self._monitor_task = asyncio.create_task(self._monitor_loop())

    async def release(self, adapter_id: str) -> None:
        async with self._cond:
            if adapter_id != self._active_id:
                self._trace.log(
                    "scheduler.release_mismatch",
                    adapter_id=adapter_id,
                    active=self._active_id,
                )
                return
            self._refcount -= 1
            if self._refcount <= 0:
                self._refcount = 0
                self._busy = False
                self._idle_since = time.monotonic()
                self._cond.notify_all()
            self._trace.log(
                "scheduler.release",
                adapter_id=adapter_id,
                refcount=self._refcount,
            )

    def active_id(self) -> str | None:
        return self._active_id

    async def _monitor_loop(self) -> None:
        while not self._shutdown:
            await asyncio.sleep(self.monitor_interval_s)
            async with self._cond:
                if (
                    self._active_id is not None
                    and not self._busy
                    and self._idle_since is not None
                    and time.monotonic() - self._idle_since >= self.idle_timeout_s
                ):
                    old_id = self._active_id
                    adapter = self._registry.get(old_id)
                    try:
                        await adapter.unload()
                    except Exception as e:
                        self._trace.log(
                            "adapter.unload_error",
                            adapter_id=old_id,
                            error=str(e),
                        )
                    idle_s = time.monotonic() - self._idle_since
                    self._trace.log("adapter.unload", adapter_id=old_id)
                    self._trace.log(
                        "scheduler.idle_unload",
                        adapter_id=old_id,
                        idle_s=idle_s,
                    )
                    self._active_id = None
                    self._idle_since = None

    async def shutdown(self) -> None:
        if self._shutdown:
            return
        self._shutdown = True
        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
        async with self._cond:
            if self._active_id is not None:
                try:
                    await self._registry.get(self._active_id).unload()
                    self._trace.log("adapter.unload", adapter_id=self._active_id)
                except Exception as e:
                    self._trace.log(
                        "adapter.unload_error",
                        adapter_id=self._active_id,
                        error=str(e),
                    )
                self._active_id = None
                self._refcount = 0
                self._busy = False
                self._cond.notify_all()