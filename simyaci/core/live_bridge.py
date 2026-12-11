import asyncio
import json
import os
import tomllib
from pathlib import Path


def _load_models_config(config_path: str | None = None) -> dict:
    if config_path is None:
        default = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "simyaci",
            "config",
            "simyaci.toml",
        )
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


def _desktop_system_prompt() -> str:
    onedrive_desktop = Path.home() / "OneDrive" / "Desktop"
    desktop = onedrive_desktop if onedrive_desktop.is_dir() else (Path.home() / "Desktop")
    return (
        "Sen Simyacı adlı yardımcı bir yerel AI asistanısın. Net, düzenli ve Türkçe cevap ver. "
        f"Kullanıcının aktif Masaüstü yolu '{desktop}' dizinidir. "
        "Masaüstünde klasör oluşturma (create_folder), dosya oluşturma/yazma (write_file), "
        "dosya okuma (read_file), klasör listeleme (list_dir), öğe taşıma/yeniden adlandırma (move_item), "
        "masaüstündeki öğeyi açma (open_item) ve sistem bilgisi alma (system_info) araçlarını kullanabilirsin."
    )


def _parse_tool_args(raw: str | dict) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


class LiveBridge:
    def __init__(self, config_path: str | None = None) -> None:
        self.mode = "mock"
        self._server_url = "http://127.0.0.1:8088"
        self._reflex_url = "http://127.0.0.1:8089"
        for url in (self._server_url, self._reflex_url):
            if self._check_health(url):
                self.mode = "live"
                break
        if self.mode == "mock":
            try:
                profiles = _load_models_config(config_path)
                if any(p.get("type", "").startswith("live") for p in profiles.values()):
                    self.mode = "live"
            except Exception:
                self.mode = "mock"

    @staticmethod
    def _check_health(url: str) -> bool:
        try:
            import httpx
            r = httpx.get(url + "/health", timeout=2.5)
            return r.status_code == 200
        except Exception:
            return False

    def _candidate_urls(self, mode: str = "auto") -> list[str]:
        m = (mode or "auto").strip().lower()
        ordered = [self._reflex_url, self._server_url] if m == "reflex" else [self._server_url, self._reflex_url]
        alive = [u for u in ordered if self._check_health(u)]
        return alive if alive else [ordered[0]]

    def health_summary(self) -> dict:
        return {
            "model_mode": self.mode,
            "orchestrator_alive": self._check_health(self._server_url),
            "reflex_alive": self._check_health(self._reflex_url),
        }

    def chat(
        self,
        message: str,
        history: list[dict] | None = None,
        enable_tools: bool = True,
        mode: str = "auto",
    ) -> dict:
        if self.mode == "mock":
            return {
                "reply": (
                    "Simyacı şu anda mock modunda çalışıyor. Gerçek model sunucusu çalışmadığı için "
                    f"bu yanıt bir simülasyondur. Mesajın: \"{message}\"\n\n"
                    "Lütfen llama-server sunucusunu başlatıp tekrar deneyin."
                ),
                "mode": "mock",
            }

        messages: list[dict] = [{"role": "system", "content": _desktop_system_prompt()}]
        if history:
            for msg in history:
                messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})
        messages.append({"role": "user", "content": message})

        tools_schema = []
        registry = None
        if enable_tools:
            try:
                from simyaci.tools.base import ToolRegistry
                registry = ToolRegistry.get_instance()
                tools_schema = registry.get_tools_schema()
            except Exception:
                tools_schema = []

        import httpx

        for target_url in self._candidate_urls(mode):
            try:
                cur_messages = list(messages)
                for _round in range(3):
                    payload: dict = {
                        "messages": cur_messages,
                        "stream": False,
                        "max_tokens": 1024,
                        "temperature": 0.6,
                        "top_p": 0.9,
                        "repeat_penalty": 1.15,
                    }
                    if tools_schema and _round < 2 and target_url == self._server_url:
                        payload["tools"] = tools_schema
                        payload["tool_choice"] = "auto"

                    resp = httpx.post(
                        target_url + "/v1/chat/completions",
                        json=payload,
                        timeout=httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=10.0),
                    )
                    if resp.status_code != 200 and "tools" in payload:
                        payload.pop("tools", None)
                        payload.pop("tool_choice", None)
                        resp = httpx.post(
                            target_url + "/v1/chat/completions",
                            json=payload,
                            timeout=httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=10.0),
                        )
                    if resp.status_code != 200:
                        break

                    data = resp.json()
                    choice = (data.get("choices") or [{}])[0]
                    msg_obj = choice.get("message") or {}
                    tool_calls = msg_obj.get("tool_calls") or []

                    if tool_calls and registry is not None:
                        cur_messages.append(
                            {
                                "role": "assistant",
                                "content": msg_obj.get("content") or "",
                                "tool_calls": tool_calls,
                            }
                        )
                        for tc in tool_calls:
                            fn = tc.get("function") or {}
                            fn_name = fn.get("name", "")
                            fn_args = _parse_tool_args(fn.get("arguments", "{}"))
                            try:
                                res = asyncio.run(registry.validate_and_execute(fn_name, fn_args))
                                out_text = res.output if res.ok else f"Hata: {res.error}"
                            except Exception as exc:
                                out_text = f"Hata: {exc}"
                            cur_messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tc.get("id", fn_name),
                                    "content": out_text,
                                }
                            )
                        continue

                    reply = (msg_obj.get("content") or "").strip()
                    if reply:
                        used_mode = "reflex" if target_url == self._reflex_url else "live"
                        return {"reply": reply, "mode": used_mode}
                    break
            except Exception:
                continue

        return {
            "reply": "Model sunucusuna bağlanılamadı. Mock yanıt: \"" + message + "\"",
            "mode": "mock",
        }

    async def chat_stream(
        self,
        message: str,
        history: list[dict] | None = None,
        enable_tools: bool = True,
        mode: str = "auto",
    ):
        """Canlı SSE token akışı (8088 ve 8089 otomatik yedekli)."""
        import time
        import httpx

        if self.mode == "mock":
            response = (
                "Simyacı şu anda mock modunda çalışıyor (gerçek model sunucusu yok).\n"
                f"Sorduğunuz şey: \"{message}\"\n"
                "Gerçek cevap almak için llama-server sunucusunu 8088 veya 8089 portunda başlatın."
            )
            for word in response.split():
                yield {"type": "token", "content": word + " ", "mode": "mock"}
                time.sleep(0.05)
            return

        messages: list[dict] = [{"role": "system", "content": _desktop_system_prompt()}]
        if history:
            for msg in history:
                messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})
        messages.append({"role": "user", "content": message})

        tools_schema = []
        registry = None
        if enable_tools:
            try:
                from simyaci.tools.base import ToolRegistry
                registry = ToolRegistry.get_instance()
                tools_schema = registry.get_tools_schema()
            except Exception:
                tools_schema = []

        timeout = httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=10.0)
        last_error = "Model sunucusuna ulaşılamadı."

        for target_url in self._candidate_urls(mode):
            used_mode = "reflex" if target_url == self._reflex_url else "live"
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    cur_messages = list(messages)
                    for _round in range(3):
                        payload: dict = {
                            "model": getattr(self, "_model", "qwen"),
                            "messages": cur_messages,
                            "stream": True,
                            "temperature": 0.6,
                            "top_p": 0.9,
                            "max_tokens": 1024,
                            "repeat_penalty": 1.15,
                        }
                        if tools_schema and _round < 2 and target_url == self._server_url:
                            payload["tools"] = tools_schema
                            payload["tool_choice"] = "auto"

                        tool_calls_acc: dict[int, dict] = {}
                        assistant_text_parts: list[str] = []

                        async with client.stream(
                            "POST",
                            target_url + "/v1/chat/completions",
                            json=payload,
                        ) as resp:
                            if resp.status_code != 200 and "tools" in payload:
                                payload.pop("tools", None)
                                payload.pop("tool_choice", None)
                                async with client.stream(
                                    "POST",
                                    target_url + "/v1/chat/completions",
                                    json=payload,
                                ) as retry_resp:
                                    if retry_resp.status_code != 200:
                                        raise RuntimeError(f"llama-server HTTP {retry_resp.status_code}")
                                    async for line in retry_resp.aiter_lines():
                                        if not line or not line.startswith("data: "):
                                            continue
                                        s = line[6:].strip()
                                        if s == "[DONE]":
                                            break
                                        chunk = json.loads(s)
                                        choice = (chunk.get("choices") or [{}])[0]
                                        delta = choice.get("delta") or {}
                                        if delta.get("content"):
                                            yield {"type": "token", "content": delta["content"], "mode": used_mode}
                                        if choice.get("finish_reason"):
                                            break
                                return

                            if resp.status_code != 200:
                                raise RuntimeError(f"llama-server HTTP {resp.status_code}")

                            async for line in resp.aiter_lines():
                                if not line:
                                    continue
                                line_str = line.decode("utf-8").strip() if isinstance(line, bytes) else line.strip()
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
                                        yield {"type": "reasoning", "content": delta["reasoning_content"], "mode": used_mode}
                                    if delta.get("content"):
                                        assistant_text_parts.append(delta["content"])
                                        yield {"type": "token", "content": delta["content"], "mode": used_mode}
                                    if delta.get("tool_calls"):
                                        for tc_delta in delta["tool_calls"]:
                                            idx = int(tc_delta.get("index", 0))
                                            entry = tool_calls_acc.setdefault(
                                                idx,
                                                {
                                                    "id": tc_delta.get("id") or f"call_{idx}",
                                                    "type": "function",
                                                    "function": {"name": "", "arguments": ""},
                                                },
                                            )
                                            if tc_delta.get("id"):
                                                entry["id"] = tc_delta["id"]
                                            fn_d = tc_delta.get("function") or {}
                                            if fn_d.get("name"):
                                                entry["function"]["name"] += fn_d["name"]
                                            if fn_d.get("arguments"):
                                                entry["function"]["arguments"] += fn_d["arguments"]
                                    if choice.get("finish_reason") in ("stop", "tool_calls", "length"):
                                        break
                                except json.JSONDecodeError:
                                    continue

                        if tool_calls_acc and registry is not None:
                            ordered_calls = [tool_calls_acc[k] for k in sorted(tool_calls_acc.keys())]
                            cur_messages.append(
                                {
                                    "role": "assistant",
                                    "content": "".join(assistant_text_parts),
                                    "tool_calls": ordered_calls,
                                }
                            )
                            for tc in ordered_calls:
                                fn = tc.get("function") or {}
                                fn_name = fn.get("name", "")
                                fn_args = _parse_tool_args(fn.get("arguments", "{}"))
                                res = await registry.validate_and_execute(fn_name, fn_args)
                                out_text = res.output if res.ok else f"Hata: {res.error}"
                                yield {"type": "token", "content": f"\n`[{fn_name}]` {out_text}\n\n", "mode": used_mode}
                                cur_messages.append(
                                    {
                                        "role": "tool",
                                        "tool_call_id": tc.get("id", fn_name),
                                        "content": out_text,
                                    }
                                )
                            continue

                        return
            except Exception as e:
                last_error = str(e).strip() or "Bilinmeyen hata"
                continue

        yield {"type": "error", "content": last_error, "mode": "live"}