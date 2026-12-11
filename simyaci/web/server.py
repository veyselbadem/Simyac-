from __future__ import annotations

# === SIMYACI REAL DB PATH RESOLVER ===
def _resolve_memory_db_path() -> str:
    env_path = os.environ.get("SIMYACI_DB_PATH", "").strip()
    if env_path:
        return env_path
    if "PYTEST_CURRENT_TEST" in os.environ:
        return "memory/test.db"
    return "memory/simyaci.db"


# === SIMYACI HYBRID ROUTER BRIDGE ===
from simyaci.core.router import HybridRouter, Route as _SimRoute


def _decide_chat_route(message: str, req_mode: str, fast_prompt: str | None) -> tuple[str, str]:
    if fast_prompt or req_mode == "reflex":
        return "reflex", "fast_prompt_or_reflex_mode"
    if req_mode == "image":
        return "image", "image_mode"
    if req_mode in {"orchestrator", "live", "self"}:
        decision = HybridRouter.decide(message)
        return req_mode, decision.reason
    decision = HybridRouter.decide(message)
    if decision.route == _SimRoute.image:
        return "image", decision.reason
    if decision.route == _SimRoute.self_:
        return "reflex", decision.reason
    return "orchestrator", decision.reason


# === SIMYACI STATUS & VRAM TELEMETRY ===
import socket as _sim_socket
import subprocess as _sim_subprocess
import urllib.error as _sim_urlerr
import urllib.request as _sim_urlreq


def _check_endpoint_health(url: str, port: int, timeout: float = 0.6) -> bool:
    try:
        req = _sim_urlreq.Request(url, method="GET")
        with _sim_urlreq.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 500:
                return True
    except (_sim_urlerr.URLError, TimeoutError, ValueError):
        pass

    try:
        with _sim_socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def _query_gpu_metrics() -> dict:
    info = {
        "vram_used_mb": 0,
        "vram_total_mb": 0,
        "vram_free_mb": 0,
        "gpu_util_pct": None,
        "gpu_temp_c": None,
    }
    try:
        out = _sim_subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=memory.used,memory.total,memory.free,utilization.gpu,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=1.5,
            stderr=_sim_subprocess.DEVNULL,
        ).strip()
        first_line = out.splitlines()[0] if out else ""
        parts = [p.strip() for p in first_line.split(",")]
        if len(parts) >= 5:
            info["vram_used_mb"] = int(float(parts[0]))
            info["vram_total_mb"] = int(float(parts[1]))
            info["vram_free_mb"] = int(float(parts[2]))
            info["gpu_util_pct"] = int(float(parts[3]))
            info["gpu_temp_c"] = int(float(parts[4]))
    except Exception:
        pass
    return info


import asyncio
import json
import os
import subprocess
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator, Generator, Optional

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from simyaci.adapters.flux2_adapter import Flux2KleinAdapter
from simyaci.core.live_bridge import LiveBridge
from simyaci.core.orchestrator import Orchestrator
from simyaci.core.planner import plan as planner_plan
from simyaci.core.registry import AdapterRegistry
from simyaci.core.scheduler import VRAMScheduler
from simyaci.core.trace import TraceWriter
from simyaci.experts.coder import CoderExpert
from simyaci.memory.store import MemoryStore

STATIC_DIR = Path(__file__).resolve().parent / "static"
OUTPUTS_DIR = Path("outputs")


def _is_endpoint_alive(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=0.8) as resp:
            return resp.status == 200
    except Exception:
        return False


def _query_gpu_vram() -> tuple[int, int]:
    if "PYTEST_CURRENT_TEST" in os.environ:
        return (0, 0)
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            timeout=1.0,
            text=True,
        ).strip()
        first_line = out.splitlines()[0]
        parts = [p.strip() for p in first_line.split(",")]
        if len(parts) >= 2:
            return (int(parts[0]), int(parts[1]))
    except Exception:
        pass
    return (0, 0)


def _parse_image_size(body: dict) -> tuple[int, int]:
    allowed = {512, 768, 1024}
    try:
        w = int(body.get("width", 512) or 512)
        h = int(body.get("height", 512) or 512)
    except (TypeError, ValueError):
        return (512, 512)
    return (w if w in allowed else 512, h if h in allowed else 512)


def _extract_image_prompt(message: str) -> Optional[str]:
    stripped = message.strip()
    lowered = stripped.lower()
    for prefix in ("/gorsel ", "/görsel ", "/image ", "/resim "):
        if lowered.startswith(prefix):
            return stripped[len(prefix):].strip()
    return None


def _extract_fast_prompt(message: str) -> Optional[str]:
    stripped = message.strip()
    lowered = stripped.lower()
    for prefix in ("/hizli ", "/hızlı ", "/reflex "):
        if lowered.startswith(prefix):
            return stripped[len(prefix):].strip()
    return None


async def _handle_local_tool_command(message: str) -> Optional[str]:
    """8088 modelini bekletmeden dogrudan masaustu ve PC islemlerini calistirir."""
    from simyaci.tools.base import ToolRegistry

    stripped = message.strip()
    lowered = stripped.lower()
    reg = ToolRegistry.get_instance()

    if lowered in ("/pc", "/donanim"):
        res = await reg.validate_and_execute("system_info", {"query": "all"})
        return f"**PC ve Sistem Durumu:**\n```\n{res.output}\n```" if res.ok else f"Hata: {res.error}"

    if lowered in ("/listele", "/masaustu", "/masaüstü") or lowered.startswith("/listele "):
        target = stripped.split(" ", 1)[1].strip() if " " in stripped else ""
        res = await reg.validate_and_execute("list_dir", {"path": target})
        if not res.ok:
            return f"Hata: {res.error}"
        items = res.output or "(Klasor bos)"
        return f"**Masaustu Icerigi:**\n```\n{items}\n```"

    for prefix in ("/klasor ", "/klasör ", "/folder "):
        if lowered.startswith(prefix):
            folder_path = stripped[len(prefix):].strip()
            res = await reg.validate_and_execute("create_folder", {"path": folder_path})
            return f"Klasor hazir: `{res.output}`" if res.ok else f"Hata: {res.error}"

    for prefix in ("/dosya ", "/file "):
        if lowered.startswith(prefix):
            rest = stripped[len(prefix):].strip()
            if "|" in rest:
                file_path, content = rest.split("|", 1)
            elif "\n" in rest:
                file_path, content = rest.split("\n", 1)
            else:
                file_path, content = rest, ""
            res = await reg.validate_and_execute(
                "write_file",
                {"path": file_path.strip(), "content": content.lstrip()},
            )
            return f"Dosya kaydedildi: `{res.output}`" if res.ok else f"Hata: {res.error}"

    for prefix in ("/oku ", "/read "):
        if lowered.startswith(prefix):
            file_path = stripped[len(prefix):].strip()
            res = await reg.validate_and_execute("read_file", {"path": file_path})
            return f"**{file_path}:**\n```\n{res.output}\n```" if res.ok else f"Hata: {res.error}"

    for prefix in ("/tasi ", "/taşı ", "/adlandir ", "/rename "):
        if lowered.startswith(prefix):
            rest = stripped[len(prefix):].strip()
            if "->" in rest:
                src_p, dst_p = rest.split("->", 1)
            elif "|" in rest:
                src_p, dst_p = rest.split("|", 1)
            else:
                return "Kullanim: `/tasi eski_ad.txt -> yeni_ad.txt`"
            res = await reg.validate_and_execute(
                "move_item",
                {"src": src_p.strip(), "dst": dst_p.strip()},
            )
            return f"Tasindi/Adlandirildi: `{res.output}`" if res.ok else f"Hata: {res.error}"

    for prefix in ("/ac ", "/aç ", "/open "):
        if lowered.startswith(prefix):
            target = stripped[len(prefix):].strip()
            res = await reg.validate_and_execute("open_item", {"path": target})
            return f"Acildi: `{res.output}`" if res.ok else f"Hata: {res.error}"

    return None


@asynccontextmanager
async def lifespan(app: FastAPI) -> Generator[None, None, None]:
    Path("memory").mkdir(parents=True, exist_ok=True)

    global memory_store, orchestrator, expert, live_bridge

    memory_store = MemoryStore(_resolve_memory_db_path())
    trace = TraceWriter(Path("memory/orchestrator_trace.jsonl"))
    trace.start_session("web-session")

    registry = AdapterRegistry.from_toml(Path("simyaci/config/simyaci.toml"), trace)
    scheduler = VRAMScheduler(registry, trace, idle_timeout_s=60, monitor_interval_s=5)

    in_pytest = "PYTEST_CURRENT_TEST" in os.environ
    live_8088 = (not in_pytest) and _is_endpoint_alive("http://127.0.0.1:8088/health")
    try:
        adapter = registry.create_adapter("orchestrator", use_dummy=not live_8088)
    except Exception:
        adapter = registry.create_adapter("orchestrator", use_dummy=True)

    app.state.flux_adapter = Flux2KleinAdapter(
        model_path=Path("models/flux2-klein-fp8"),
        output_dir=OUTPUTS_DIR / "images",
        use_dummy=in_pytest or (not Path("models/flux2-klein-fp8/model_index.json").exists()),
    )

    expert = CoderExpert(
        adapter_id="orchestrator",
        role="coder",
        adapter=adapter,
    )

    app.state.orchestrator = Orchestrator(
        scheduler=scheduler,
        registry=registry,
        experts={"coder": expert},
        trace=trace,
        planner=planner_plan,
    )

    live_bridge = LiveBridge()
    app.state.live_bridge = live_bridge

    yield

    if scheduler is not None:
        try:
            await scheduler.shutdown()
        except Exception as exc:
            trace.log("scheduler.shutdown_error", error=str(exc))

    trace.close()
    if memory_store:
        memory_store.close()


app = FastAPI(title="Simyacı Web API", version="0.1.0", lifespan=lifespan)
(OUTPUTS_DIR / "images").mkdir(parents=True, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")

_offline_mode = False


@app.get("/api/offline")
async def get_offline() -> dict[str, bool]:
    """Offline mod durumunu döndürür."""
    return {"offline": _offline_mode}


@app.post("/api/offline")
async def post_offline(body: dict) -> dict:
    """Offline modunu açar veya kapatır."""
    global _offline_mode
    _offline_mode = bool(body.get("offline", False))
    return {"offline": _offline_mode}


@app.get("/")
async def get_index() -> Response:
    """Ana HTML sayfasını döner."""
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return {"error": "index.html not found"}


class StatusResponse(BaseModel):
    active_model: str = "reflex"
    vram_used_mb: int = 0
    vram_total_mb: int = 0
    vram_free_mb: int = 0
    gpu_util_pct: int | None = None
    gpu_temp_c: int | None = None
    online: bool = False
    mode: str = "offline"
    model: str = "reflex"
    gpu_online: bool = False
    reflex_online: bool = False
    models: list[str] = ["orchestrator", "reflex", "image"]


@app.get("/api/status", response_model=StatusResponse)
async def get_status() -> StatusResponse:
    """Aktif model, gercek 8088/8089 sagligi, VRAM durumu ve profillerin listesini doner."""
    gpu_online = _check_endpoint_health("http://127.0.0.1:8088/health", 8088)
    reflex_online = _check_endpoint_health("http://127.0.0.1:8089/health", 8089)
    metrics = _query_gpu_metrics()

    if gpu_online:
        active_model = "Qwen3.5-9B (8088 GPU)"
        mode = "live"
    elif reflex_online:
        active_model = "Qwen3.5-0.8B (8089 CPU)"
        mode = "reflex"
    else:
        active_model = "Cevrimdisi"
        mode = "offline"

    return StatusResponse(
        active_model=active_model,
        vram_used_mb=int(metrics["vram_used_mb"] or 0),
        vram_total_mb=int(metrics["vram_total_mb"] or 0),
        vram_free_mb=int(metrics["vram_free_mb"] or 0),
        gpu_util_pct=metrics["gpu_util_pct"],
        gpu_temp_c=metrics["gpu_temp_c"],
        online=bool(gpu_online or reflex_online),
        mode=mode,
        model=active_model,
        gpu_online=gpu_online,
        reflex_online=reflex_online,
        models=["orchestrator", "reflex", "image"],
    )


class SessionCreate(BaseModel):
    title: str = ""


@app.post("/api/sessions")
async def create_session(body: SessionCreate) -> dict[str, str]:
    """Yeni oturum açar."""
    sid = memory_store.create_session(title=body.title)
    return {"session_id": sid}


class SessionListItem(BaseModel):
    session_id: str
    title: str
    created_at: str


@app.get("/api/sessions", response_model=list[SessionListItem])
async def list_sessions() -> list[SessionListItem]:
    """SQLite'taki oturumları listeler."""
    sessions = memory_store.list_sessions()
    return [SessionListItem(session_id=s["session_id"], title=s["title"], created_at=s["created_at"]) for s in sessions]


class ChatMessage(BaseModel):
    role: str = "user"
    content: str


@app.get("/api/sessions/{session_id}/messages")
async def get_session_messages(session_id: str) -> dict:
    """Seçili oturumun mesajlarını döndürür."""
    messages = memory_store.get_messages(session_id)
    return {"session_id": session_id, "messages": messages}


@app.delete("/api/sessions/{session_id}")
async def delete_session_api(session_id: str):
    """Oturumu ve mesajlarını siler; oturum yoksa gerçek HTTP 404 döndürür."""
    deleted = memory_store.delete_session(session_id)
    if deleted:
        return {"status": "deleted", "session_id": session_id}
    return JSONResponse(status_code=404, content={"error": "session not found", "session_id": session_id})

@app.post("/api/chat")
async def chat_endpoint(request: Request) -> dict:
    """Tek seferde yanıt veren sohbet uç noktası (HybridRouter + Orchestrator)."""
    body = await request.json()
    message = str(body.get("message", "")).strip()
    session_id = body.get("session_id", None)

    if not message:
        return {"reply": "Lütfen bir mesaj yazın.", "mode": "mock", "session_id": session_id}

    if session_id:
        sessions = memory_store.list_sessions()
        if not any(s["session_id"] == session_id for s in sessions):
            session_id = None

    if not session_id:
        title = message[:40] if len(message) > 40 else message
        session_id = memory_store.create_session(title=title)

    prev_messages = memory_store.get_messages(session_id)
    memory_store.add_message(session_id, "user", message)

    local_tool_reply = await _handle_local_tool_command(message)
    if local_tool_reply is not None:
        memory_store.add_message(session_id, "assistant", local_tool_reply)
        return {"reply": local_tool_reply, "mode": "tool", "session_id": session_id}

    req_mode = str(body.get("mode", "auto")).strip().lower()
    fast_prompt = _extract_fast_prompt(message)
    effective_message = fast_prompt if fast_prompt else message
    routed_mode, route_reason = _decide_chat_route(effective_message, req_mode, fast_prompt)

    req_w, req_h = _parse_image_size(body)
    img_prompt = (_extract_image_prompt(message) or message) if routed_mode == "image" else _extract_image_prompt(message)
    if img_prompt:
        flux = app.state.flux_adapter
        img_res = await asyncio.to_thread(flux.generate, prompt=img_prompt, width=req_w, height=req_h, num_inference_steps=4)
        flux.unload()
        rel_url = f"/outputs/images/{Path(img_res.image_path).name}"
        reply_text = f"![Gorsel]({rel_url})\n\nGorsel olusturuldu ({Path(img_res.image_path).name}, {img_res.elapsed_s} sn, seed: {img_res.seed})."
        memory_store.add_message(session_id, "assistant", reply_text)
        return {"reply": reply_text, "image_url": rel_url, "mode": "image", "route_reason": route_reason, "session_id": session_id}

    orchestrator = getattr(app.state, "orchestrator", None)
    in_pytest = "PYTEST_CURRENT_TEST" in os.environ
    if orchestrator is not None and not in_pytest:
        preferred_role = "self" if routed_mode == "reflex" else None
        result = await orchestrator.run(effective_message, preferred_role=preferred_role)
        if getattr(result, "output", None):
            memory_store.add_message(session_id, "assistant", result.output)
            return {
                "reply": result.output,
                "mode": routed_mode,
                "route_reason": route_reason,
                "session_id": session_id,
            }

    if (not in_pytest) and (not _offline_mode) and live_bridge and getattr(live_bridge, "mode", None) == "live":
        live_res = await asyncio.to_thread(
            live_bridge.chat,
            effective_message,
            history=prev_messages,
            mode="reflex" if routed_mode == "reflex" else "auto",
        )
        reply_text = live_res.get("reply", "")
        if reply_text:
            memory_store.add_message(session_id, "assistant", reply_text)
            return {"reply": reply_text, "mode": live_res.get("mode", "reflex"), "route_reason": route_reason, "session_id": session_id}


    if orchestrator is not None:
        result = await orchestrator.run(effective_message)
        memory_store.add_message(session_id, "assistant", result.output)
        return {"reply": result.output, "mode": "orchestrator", "route_reason": route_reason, "session_id": session_id}

    return {"reply": "Aktif model bulunamadı.", "mode": "offline", "session_id": session_id}

@app.post("/api/chat/stream")
async def chat_stream_endpoint(request: Request) -> StreamingResponse:
    """SSE streaming endpoint - Orchestrator + reasoning akışı ve 8089 reflex fallback."""
    body = await request.json()
    message = str(body.get("message", "")).strip()
    session_id = body.get("session_id", None)

    if not message:
        return StreamingResponse(_stream_empty(message), media_type="text/event-stream")

    if session_id:
        sessions = memory_store.list_sessions()
        if not any(s["session_id"] == session_id for s in sessions):
            session_id = None

    if not session_id:
        title = message[:40] if len(message) > 40 else message
        session_id = memory_store.create_session(title=title)

    prev_messages = memory_store.get_messages(session_id)
    memory_store.add_message(session_id, "user", message)
    orchestrator = getattr(app.state, "orchestrator", None)

    async def generate():
        local_tool_reply = await _handle_local_tool_command(message)
        if local_tool_reply is not None:
            memory_store.add_message(session_id, "assistant", local_tool_reply)
            yield f"data: {json.dumps({'type': 'meta', 'session_id': session_id, 'mode': 'tool'}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'token', 'content': local_tool_reply, 'mode': 'tool'}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'session_id': session_id}, ensure_ascii=False)}\n\n"
            return

        req_mode = str(body.get("mode", "auto")).strip().lower()
        req_w, req_h = _parse_image_size(body)
        img_prompt = (_extract_image_prompt(message) or message) if req_mode == "image" else _extract_image_prompt(message)
        if img_prompt:
            yield f"data: {json.dumps({'type': 'meta', 'session_id': session_id, 'mode': 'image'}, ensure_ascii=False)}\n\n"
            flux = app.state.flux_adapter
            img_res = await asyncio.to_thread(flux.generate, prompt=img_prompt, width=req_w, height=req_h, num_inference_steps=4)
            flux.unload()
            rel_url = f"/outputs/images/{Path(img_res.image_path).name}"
            reply_text = f"![Gorsel]({rel_url})\n\nGorsel olusturuldu (`{Path(img_res.image_path).name}`, {img_res.elapsed_s} sn, seed: {img_res.seed})."
            memory_store.add_message(session_id, "assistant", reply_text)
            yield f"data: {json.dumps({'type': 'token', 'content': reply_text, 'mode': 'image'}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'session_id': session_id}, ensure_ascii=False)}\n\n"
            return

        fast_prompt = _extract_fast_prompt(message)
        effective_message = fast_prompt if fast_prompt else message
        routed_mode, route_reason = _decide_chat_route(effective_message, req_mode, fast_prompt)
        in_pytest = "PYTEST_CURRENT_TEST" in os.environ

        full_reply = []
        stream_mode = routed_mode or "orchestrator"
        yield f"data: {json.dumps({'type': 'meta', 'session_id': session_id, 'mode': stream_mode, 'route_reason': route_reason}, ensure_ascii=False)}\n\n"

        preferred_role = "self" if routed_mode == "reflex" else None
        orch_failed = False

        if orchestrator is not None and hasattr(orchestrator, "run_stream"):
            try:
                async for chunk in orchestrator.run_stream(effective_message, history=prev_messages, preferred_role=preferred_role):
                    if chunk:
                        r_part, c_part = _extract_reasoning_and_content(str(chunk))
                        if r_part:
                            yield f"data: {json.dumps({'type': 'reasoning', 'content': r_part, 'mode': stream_mode}, ensure_ascii=False)}\n\n"
                        if c_part:
                            full_reply.append(c_part)
                            yield f"data: {json.dumps({'type': 'token', 'content': c_part, 'mode': stream_mode}, ensure_ascii=False)}\n\n"
            except TypeError:
                try:
                    async for chunk in orchestrator.run_stream(effective_message, history=prev_messages):
                        if chunk:
                            r_part, c_part = _extract_reasoning_and_content(str(chunk))
                            if r_part:
                                yield f"data: {json.dumps({'type': 'reasoning', 'content': r_part, 'mode': stream_mode}, ensure_ascii=False)}\n\n"
                            if c_part:
                                full_reply.append(c_part)
                                yield f"data: {json.dumps({'type': 'token', 'content': c_part, 'mode': stream_mode}, ensure_ascii=False)}\n\n"
                except Exception:
                    orch_failed = True
            except Exception:
                orch_failed = True

        active_bridge = getattr(app.state, "live_bridge", None) or live_bridge
        if (not full_reply or orch_failed) and (not in_pytest) and (not _offline_mode) and active_bridge and getattr(active_bridge, "mode", None) == "live":
            fallback_mode = "reflex" if routed_mode == "reflex" else "auto"
            async for ev in active_bridge.chat_stream(effective_message, history=prev_messages, mode=fallback_mode):
                ev_type = ev.get("type")
                ev_content = ev.get("content", "")
                if ev_type == "reasoning" and ev_content:
                    yield f"data: {json.dumps({'type': 'reasoning', 'content': ev_content, 'mode': ev.get('mode', fallback_mode)}, ensure_ascii=False)}\n\n"
                elif ev_type == "token" and ev_content:
                    r_part, c_part = _extract_reasoning_and_content(str(ev_content))
                    if r_part:
                        yield f"data: {json.dumps({'type': 'reasoning', 'content': r_part, 'mode': ev.get('mode', fallback_mode)}, ensure_ascii=False)}\n\n"
                    if c_part:
                        full_reply.append(c_part)
                        yield f"data: {json.dumps({'type': 'token', 'content': c_part, 'mode': ev.get('mode', fallback_mode)}, ensure_ascii=False)}\n\n"
                elif ev_type == "error":
                    yield f"data: {json.dumps({'type': 'error', 'content': ev_content or 'error'}, ensure_ascii=False)}\n\n"

        if full_reply:
            memory_store.add_message(session_id, "assistant", "".join(full_reply))

        yield f"data: {json.dumps({'type': 'done', 'session_id': session_id}, ensure_ascii=False)}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")

# === SIMYACI REASONING EXTRACTOR ===
import re as _sim_re


def _extract_reasoning_and_content(raw_text: str) -> tuple[str, str]:
    if not raw_text:
        return "", ""
    thoughts = _sim_re.findall(r"<think>(.*?)</think>", raw_text, flags=_sim_re.DOTALL | _sim_re.IGNORECASE)
    cleaned = _sim_re.sub(r"<think>.*?</think>", "", raw_text, flags=_sim_re.DOTALL | _sim_re.IGNORECASE)
    reasoning_txt = "\n".join(t.strip() for t in thoughts if t and t.strip())
    return reasoning_txt, cleaned



async def _stream_empty(message: str) -> AsyncGenerator[str, None]:
    empty_msg = "Lütfen bir mesaj yazın." if not str(message or "").strip() else ""
    yield f"data: {json.dumps({'type': 'meta', 'session_id': '', 'mode': 'mock'}, ensure_ascii=False)}\n\n"
    yield f"data: {json.dumps({'type': 'token', 'content': empty_msg, 'mode': 'mock'}, ensure_ascii=False)}\n\n"
    yield f"data: {json.dumps({'type': 'done', 'session_id': ''}, ensure_ascii=False)}\n\n"

@app.websocket("/ws/voice")
async def websocket_voice(websocket: WebSocket):
    """Ses WebSocket endpoint'i - barge_in testi için."""
    await websocket.accept()
    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if message.get("type") == "websocket.receive":
                if message.get("bytes"):
                    await websocket.send_text("voice_response")
                elif message.get("text"):
                    try:
                        data = json.loads(message["text"])
                        if data.get("type") == "barge_in":
                            await websocket.send_json({"type": "interrupted"})
                        else:
                            await websocket.send_text("voice_response")
                    except (json.JSONDecodeError, KeyError):
                        await websocket.send_text("voice_response")
    except WebSocketDisconnect:
        pass