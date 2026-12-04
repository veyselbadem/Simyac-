"""DummyAdapter - test ve geliştirme için no-op adaptör."""

from __future__ import annotations

from typing import AsyncIterator

from ..core.adapter import ModelAdapter
from ..core.models import GenerateParams, GenerateResult
from ..core.trace import TraceWriter


class DummyAdapter(ModelAdapter):
    """load/unload no-op. params['fail']=True ise hata fırlatır.

    generate_stream, params['stream_chunks'] listesini yield eder.
    fail_on_load=True ise load() RuntimeError fırlatır.
    """

    def __init__(
        self,
        config: object,
        trace: TraceWriter,
        response: str = "dummy",
        stream_chunks: list[str] | None = None,
        fail_on_load: bool = False,
    ) -> None:
        super().__init__(config, trace)
        self.response = response
        self.stream_chunks = stream_chunks or []
        self.fail_on_load = fail_on_load
        self._loaded = False

    async def load(self) -> None:
        if self.fail_on_load:
            raise RuntimeError("dummy load failure")
        self._loaded = True
        self.trace.log("adapter.load", adapter_id=self.config.name, model=self.config.model_path)

    async def unload(self) -> None:
        self._loaded = False
        self.trace.log("adapter.unload", adapter_id=self.config.name)

    async def generate(self, prompt: str, params: GenerateParams) -> GenerateResult:
        self.trace.log(
            "generate.start",
            adapter_id=self.config.name,
            prompt_len=len(prompt),
            temperature=params.temperature,
            max_tokens=params.max_tokens,
        )

        if params.__dict__.get("fail", False) or getattr(params, "fail", False):
            raise RuntimeError("simulated failure")

        self.trace.log(
            "generate.end",
            adapter_id=self.config.name,
            tokens_out=len(self.response),
            finish_reason="stop",
        )

        return GenerateResult(
            text=self.response,
            tokens_in=len(prompt),
            tokens_out=len(self.response),
            finish_reason="stop",
        )

    async def generate_stream(
        self, prompt: str, params: GenerateParams
    ) -> AsyncIterator[str]:
        self.trace.log(
            "generate_stream.start",
            adapter_id=self.config.name,
            prompt_len=len(prompt),
        )

        for chunk in self.stream_chunks:
            yield chunk

        self.trace.log(
            "generate_stream.end",
            adapter_id=self.config.name,
        )

    def is_loaded(self) -> bool:
        return self._loaded