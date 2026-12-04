"""Pydantic v2 veri modelleri."""

from __future__ import annotations

from enum import Enum
from uuid import uuid4
from typing import Any

from pydantic import BaseModel, Field


class ModelConfig(BaseModel):
    """simyaci.toml [adapters.X] bölümünün karşılığı."""

    name: str
    engine: str  # "llamacpp" | "diffusers" (bu görevde sadece string)
    model_path: str
    role: str  # "self" | "coder" | "image"
    priority: int = 100
    # Engine-özel opsiyonel alanlar (bu görevde kullanılmıyor ama şema hazır):
    n_ctx: int | None = None
    n_gpu_layers: int | None = None


class GenerateParams(BaseModel):
    """generate/generate_stream için parametre torbası."""

    temperature: float = 0.2
    max_tokens: int = 2048
    stop: list[str] = Field(default_factory=list)
    seed: int | None = None
    json_schema: dict[str, Any] | None = None  # grammar-constrained decoding için (G1.2)
    images: list[bytes] | None = None  # çok kipli girdi (sonraki faz)


class GenerateResult(BaseModel):
    text: str
    tokens_in: int = 0
    tokens_out: int = 0
    finish_reason: str = "stop"  # "stop" | "length" | "error"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class Task(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    role: str
    instruction: str
    context: dict[str, Any] = Field(default_factory=dict)
    status: TaskStatus = TaskStatus.PENDING


class TaskResult(BaseModel):
    task_id: str
    output: str = ""
    error: str | None = None
    trace_id: str | None = None


class PlanStep(BaseModel):
    role: str  # "self" | "coder" | "image" | "tool:shell" ...
    instruction: str
    depends_on: list[str] = Field(default_factory=list)  # adım id'leri


class Plan(BaseModel):
    steps: list[PlanStep]