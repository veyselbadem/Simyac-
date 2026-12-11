"""LlamaServerAdapter - llama-cpp-python HTTP sunucu üzerinden model erişimi.

G1.1: httpx.AsyncClient ile 127.0.0.1:8088 (veya config'teki base_url) üzerindeki
llama-server'a bağlanarak generate/generate_stream sağlar.
"""

from __future__ import annotations

import json
from typing import AsyncIterator

import httpx

from ..core.adapter import ModelAdapter
from ..core.models import GenerateParams, GenerateResult
from ..core.trace import TraceWriter


class LlamaServerAdapter(ModelAdapter):
    """llama-cpp-python sunucu (OpenAI uyumlu /v1/chat/completions) adaptörü."""

    def __init__(
        self,
        config: object,
        trace: TraceWriter,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(config, trace)
        self.base_url: str = getattr(config, "base_url", "http://127.0.0.1:8088")
        self.model_name: str = getattr(config, "model_path", "") or getattr(
            config, "name", "qwen"
        )
        self.timeout: float = float(getattr(config, "timeout", 120.0))
        self._client: httpx.AsyncClient | None = client
        self._loaded: bool = False

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def load(self) -> None:
        client = await self._ensure_client()
        try:
            response = await client.get(f"{self.base_url}/health")
        except httpx.RequestError as exc:
            self._loaded = False
            raise RuntimeError(
                f"llama-server sağlıklı değil ({self.base_url}/health): {exc}"
            ) from exc
        if response.status_code != 200:
            self._loaded = False
            raise RuntimeError(
                f"llama-server sağlık kontrolü başarısız: HTTP {response.status_code}"
            )
        self._loaded = True
        self.trace.log(
            "adapter.load",
            adapter_id=self.config.name,
            model=self.model_name,
            base_url=self.base_url,
        )

    async def unload(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
        self._loaded = False
        self.trace.log("adapter.unload", adapter_id=self.config.name)

    def is_loaded(self) -> bool:
        return self._loaded

    async def generate(self, prompt: str, params: GenerateParams) -> GenerateResult:
        if not self._loaded:
            raise RuntimeError(f"Adapter '{self.config.name}' yüklü değil (load çağrılmamış).")

        client = await self._ensure_client()

        # İçerik: düz string veya çok kipli (image_url) liste
        if params.images:
            message_content: list[dict] = [{"type": "text", "text": prompt}]
            for img in params.images:
                message_content.append({"type": "image_url", "image_url": {"url": img}})
        else:
            message_content = prompt

        payload = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": message_content}],
            "stream": False,
            "temperature": params.temperature,
            "max_tokens": params.max_tokens,
        }
        if params.json_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "simyaci_schema",
                    "strict": True,
                    "schema": params.json_schema,
                },
            }
        if params.stop:
            payload["stop"] = params.stop
        if params.seed is not None:
            payload["seed"] = params.seed

        self.trace.log(
            "generate.start",
            adapter_id=self.config.name,
            prompt_len=len(prompt),
            temperature=params.temperature,
            max_tokens=params.max_tokens,
        )

        try:
            response = await client.post(
                f"{self.base_url}/v1/chat/completions", json=payload
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            self.trace.log(
                "generate.error",
                adapter_id=self.config.name,
                status=exc.response.status_code,
            )
            raise RuntimeError(
                f"llama-server generate hatası: HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            self.trace.log("generate.error", adapter_id=self.config.name, error=str(exc))
            raise RuntimeError(f"llama-server bağlantı hatası: {exc}") from exc

        data = response.json()
        text = ""
        try:
            choices = data.get("choices", [])
            if choices:
                message = choices[0].get("message", {})
                text = message.get("content", "") or ""
        except (AttributeError, TypeError):
            text = ""

        usage = data.get("usage", {})
        tokens_in = usage.get("prompt_tokens", len(prompt))
        tokens_out = usage.get("completion_tokens", len(text))

        self.trace.log(
            "generate.end",
            adapter_id=self.config.name,
            tokens_out=tokens_out,
            finish_reason="stop",
        )

        return GenerateResult(
            text=text,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            finish_reason="stop",
        )

    async def generate_stream(
        self, prompt: str, params: GenerateParams
    ) -> AsyncIterator[str]:
        if not self._loaded:
            raise RuntimeError(f"Adapter '{self.config.name}' yüklü değil (load çağrılmamış).")

        client = await self._ensure_client()

        # İçerik: düz string veya çok kipli (image_url) liste
        if params.images:
            message_content: list[dict] = [{"type": "text", "text": prompt}]
            for img in params.images:
                message_content.append({"type": "image_url", "image_url": {"url": img}})
        else:
            message_content = prompt

        payload = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": message_content}],
            "stream": True,
            "temperature": params.temperature,
            "max_tokens": params.max_tokens,
        }
        if params.json_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "simyaci_schema",
                    "strict": True,
                    "schema": params.json_schema,
                },
            }
        if params.stop:
            payload["stop"] = params.stop
        if params.seed is not None:
            payload["seed"] = params.seed

        self.trace.log(
            "generate_stream.start",
            adapter_id=self.config.name,
            prompt_len=len(prompt),
        )

        try:
            async with client.stream(
                "POST", f"{self.base_url}/v1/chat/completions", json=payload
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    line = line.strip()
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        delta = (chunk.get("choices") or [{}])[0].get("delta", {})
                        content = delta.get("content")
                        if content:
                            yield content
                    except json.JSONDecodeError:
                        continue
        except httpx.HTTPStatusError as exc:
            self.trace.log(
                "generate_stream.error",
                adapter_id=self.config.name,
                status=exc.response.status_code,
            )
            raise RuntimeError(
                f"llama-server stream hatası: HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            self.trace.log("generate_stream.error", adapter_id=self.config.name, error=str(exc))
            raise RuntimeError(f"llama-server stream bağlantı hatası: {exc}") from exc

        self.trace.log("generate_stream.end", adapter_id=self.config.name)
