import os
import tomllib


def _load_models_config(config_path: str | None = None) -> dict:
    if config_path is None:
        default = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "simyaci", "config", "simyaci.toml")
        if os.path.exists(default):
            config_path = default
        else:
            config_path = "c:/Simyaci/simyaci/config/simyaci.toml"
    if not os.path.isabs(config_path):
        config_path = os.path.abspath(config_path)
    if not os.path.exists(config_path):
        return {}
    with open(config_path, "rb") as f:
        data = tomllib.load(f)
    return data.get("models", {})


class LiveBridge:
    def __init__(self, config_path: str | None = None) -> None:
        self.mode = "mock"
        self._server_url = "http://127.0.0.1:8088"
        # Önce sunucuya doğrudan bağlanmayı dene (lama-server çalışıyorsa live mod)
        try:
            import httpx
            response = httpx.get(self._server_url + "/health", timeout=3.0)
            if response.status_code == 200:
                self.mode = "live"
        except Exception:
            pass
        # Sunucuya bağlanılamadıysa config'e bak (type = "live" olan profil var mı?)
        if self.mode == "mock":
            try:
                profiles = _load_models_config(config_path)
                if any(
                    p.get("type", "").startswith("live") for p in profiles.values()
                ):
                    self.mode = "live"
            except Exception:
                self.mode = "mock"

    def health_summary(self) -> dict:
        return {"model_mode": self.mode}

    def chat(self, message: str, history: list[dict] | None = None, enable_tools: bool = True) -> dict:
        if self.mode == "mock":
            # Mock modunda da kullanıcıya anlamlı bir yanıt dön
            return {
                "reply": "Simyacı şu anda mock modunda çalışıyor. Gerçek model sunucusu çalışmadığı için bu yanıt bir simülasyondur. Mesajın: \"" + message + "\"\n\nLütfen llama-cpp-python sunucusunu başlatıp tekrar deneyin.",
                "mode": "mock",
            }

        # Build the messages list: system prompt + history + current user message
        system_msg = {"role": "system", "content": "Sen yardımcı bir AI asistanısın. Kısa ve yardımcı cevap ver."}
        messages = [system_msg]

        if history:
            for msg in history:
                messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})

        messages.append({"role": "user", "content": message})

        import httpx
        import json
        full_reply = []
        try:
            with httpx.stream(
                "POST",
                self._server_url + "/v1/chat/completions",
                json={"messages": messages, "stream": True, "max_tokens": 1024, "temperature": 0.6, "top_p": 0.9, "repeat_penalty": 1.15},
                timeout=httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0),
            ) as response:
                if response.status_code == 200:
                    for line in response.iter_lines():
                        if not line:
                            continue
                        line_str = line.decode("utf-8").strip() if isinstance(line, bytes) else line.strip()
                        if not line_str.startswith("data:"):
                            continue
                        data_str = line_str[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            data = json.loads(data_str)
                            delta = data.get("choices", [{}])[0].get("delta", {})
                            if delta.get("content"):
                                full_reply.append(delta["content"])
                            if data.get("choices", [{}])[0].get("finish_reason"):
                                break
                        except json.JSONDecodeError:
                            pass
        except Exception:
            # Bağlantı hatası olduğunda mock mode'a düş
            return {
                "reply": "Model sunucusuna bağlanılamadı. Mock yanıt: \"" + message + "\"",
                "mode": "mock",
            }

        return {"reply": "".join(full_reply) or "Cevap üretilemedi.", "mode": "live"}
    async def chat_stream(
        self,
        message: str,
        history: list[dict] | None = None,
        enable_tools: bool = True,
    ):
        """Canl? SSE token ak??? ?retir."""
        import json
        import time
        import httpx

        if self.mode == "mock":
            # Mock modunda kullanıcının mesajına yanıt veren bir simülasyon (echo değil)
            response = (
                "Simyacı şu anda mock modunda çalışıyor (gerçek model sunucusu yok).\n"
                f"Sorduğunuz şey: \"{message}\"\n"
                "Gerçek cevap almak için llama-cpp-python sunucusunu 8088 portunda başlatın."
            )
            for word in response.split():
                yield {"type": "token", "content": word + " ", "mode": "mock"}
                time.sleep(0.05)
            return

        messages = [
            {
                "role": "system",
                "content": "Sen Simyac? adl? yard?mc? bir yerel AI asistan?s?n. K?sa, net ve T?rk?e cevap ver.",
            }
        ]
        if history:
            for msg in history:
                messages.append(
                    {
                        "role": msg.get("role", "user"),
                        "content": msg.get("content", ""),
                    }
                )
        messages.append({"role": "user", "content": message})

        # Payload with reasoning-loop kici ayarlar
        payload = {
            "model": getattr(self, "_model", "qwen"),
            "messages": messages,
            "stream": True,
            "temperature": 0.6,
            "top_p": 0.9,
            "max_tokens": 1024,
            "repeat_penalty": 1.15,
        }
        # Stop tokenizer'ları ekle (modelin sonsuz döngüye girmemesi için)
        payload.setdefault("stop", ["\n\n", "---"])

        if enable_tools:
            try:
                # Araç şemasını ekle (varsa)
                from simyaci.tools.registry import ToolRegistry
                registry = ToolRegistry.get_instance()
                if registry._tools:
                    payload["tools"] = registry.get_tools_schema()
            except Exception:
                pass

        timeout = httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0)

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream(
                    "POST",
                    self._server_url + "/v1/chat/completions",
                    json=payload,
                ) as resp:
                    if resp.status_code != 200:
                        raise RuntimeError(f"llama-server HTTP {resp.status_code}")
                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        line_str = (
                            line.decode("utf-8").strip()
                            if isinstance(line, bytes)
                            else line.strip()
                        )
                        if not line_str.startswith("data: "):
                            continue
                        s = line_str[6:].strip()
                        if s == "[DONE]":
                            break
                        try:
                            chunk = json.loads(s)
                            choice = (chunk.get("choices") or [{}])[0]
                            delta = choice.get("delta") or {}
                            if delta.get("reasoning_content"):
                                yield {"type": "reasoning", "content": delta["reasoning_content"], "mode": "live"}
                            if delta.get("content"):
                                yield {"type": "token", "content": delta["content"], "mode": "live"}
                            if delta.get("tool_calls"):
                                yield {"type": "tool_call", "content": delta["tool_calls"], "mode": "live"}
                            if choice.get("finish_reason"):
                                break
                        except json.JSONDecodeError:
                            continue
        except Exception as e:
            # Hata durumunda hata SSE eventi yield et; caller (server) capture edecek
            error_msg = str(e).strip() or "Bilinmelememe hata"
            yield {"type": "error", "content": error_msg, "mode": "live"}
            return
