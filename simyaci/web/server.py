from __future__ import annotations

import asyncio
import json
import os
import subprocess
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator, Generator, Optional

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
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

    memory_store = MemoryStore("memory/test.db")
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
async def get_offline() -> Response:
    """Offline mod durumunu döndürür."""
    return Response(content=json.dumps(f"offline: {_offline_mode}"), media_type="application/json")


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
    models: list[str] = ["orchestrator", "reflex", "image"]


@app.get("/api/status", response_model=StatusResponse)
async def get_status() -> StatusResponse:
    """Aktif model, VRAM durumu ve profillerin listesini döner."""
    used_mb, total_mb = _query_gpu_vram()
    return StatusResponse(
        active_model=live_bridge.mode if live_bridge else "mock",
        vram_used_mb=used_mb,
        vram_total_mb=total_mb,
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
async def delete_session_api(session_id: str) -> dict:
    """Oturumu ve mesajlarını siler."""
    deleted = memory_store.delete_session(session_id)
    if deleted:
        return {"status": "deleted", "session_id": session_id}
    return {"error": "session not found"}, 404


@app.post("/api/chat")
async def chat_endpoint(request: Request) -> dict:
    """Tek seferde yanıt veren sohbet uç noktası."""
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
    req_w, req_h = _parse_image_size(body)
    img_prompt = (_extract_image_prompt(message) or message) if req_mode == "image" else _extract_image_prompt(message)
    if img_prompt:
        flux = app.state.flux_adapter
        img_res = await asyncio.to_thread(flux.generate, prompt=img_prompt, width=req_w, height=req_h, num_inference_steps=4)
        flux.unload()
        rel_url = f"/outputs/images/{Path(img_res.image_path).name}"
        reply_text = f"![Gorsel]({rel_url})\n\nGorsel olusturuldu (`{Path(img_res.image_path).name}`, {img_res.elapsed_s} sn, seed: {img_res.seed})."
        memory_store.add_message(session_id, "assistant", reply_text)
        return {"reply": reply_text, "image_url": rel_url, "mode": "image", "session_id": session_id}

    fast_prompt = _extract_fast_prompt(message)
    effective_message = fast_prompt if fast_prompt else message
    effective_mode = "reflex" if fast_prompt else req_mode

    in_pytest = "PYTEST_CURRENT_TEST" in os.environ
    if (not in_pytest) and (not _offline_mode) and live_bridge and live_bridge.mode == "live":
        live_res = await asyncio.to_thread(
            live_bridge.chat,
            effective_message,
            history=prev_messages,
            mode=effective_mode,
        )
        reply_text = live_res.get("reply", "")
        memory_store.add_message(session_id, "assistant", reply_text)
        return {"reply": reply_text, "mode": live_res.get("mode", "live"), "session_id": session_id}

    orchestrator = app.state.orchestrator
    result = await orchestrator.run(effective_message)
    memory_store.add_message(session_id, "assistant", result.output)
    return {"reply": result.output, "mode": "orchestrator", "session_id": session_id}


@app.post("/api/chat/stream")
async def chat_stream_endpoint(request: Request) -> StreamingResponse:
    """SSE streaming endpoint - token kelime kelime akışı."""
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
    orchestrator = app.state.orchestrator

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
        effective_mode = "reflex" if fast_prompt else req_mode

        in_pytest = "PYTEST_CURRENT_TEST" in os.environ
        if (not in_pytest) and (not _offline_mode) and live_bridge and live_bridge.mode == "live":
            full_reply = []
            yield f"data: {json.dumps({'type': 'meta', 'session_id': session_id, 'mode': effective_mode}, ensure_ascii=False)}\n\n"
            async for ev in live_bridge.chat_stream(effective_message, history=prev_messages, mode=effective_mode):
                if ev.get("type") == "token" and ev.get("content"):
                    full_reply.append(ev["content"])
                    yield f"data: {json.dumps({'type': 'token', 'content': ev['content'], 'mode': ev.get('mode', 'live')}, ensure_ascii=False)}\n\n"
                elif ev.get("type") == "error":
                    yield f"data: {json.dumps({'type': 'error', 'content': ev.get('content', 'error')}, ensure_ascii=False)}\n\n"
            if full_reply:
                memory_store.add_message(session_id, "assistant", "".join(full_reply))
            yield f"data: {json.dumps({'type': 'done', 'session_id': session_id}, ensure_ascii=False)}\n\n"
            return

        full_reply = []
        yield f"data: {json.dumps({'type': 'meta', 'session_id': session_id, 'mode': 'orchestrator'}, ensure_ascii=False)}\n\n"

        try:
            async for chunk in orchestrator.run_stream(effective_message, history=prev_messages):
                if chunk:
                    full_reply.append(chunk)
                    yield f"data: {json.dumps({'type': 'token', 'content': chunk, 'mode': 'orchestrator'}, ensure_ascii=False)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'content': str(exc)}, ensure_ascii=False)}\n\n"

        if full_reply:
            memory_store.add_message(session_id, "assistant", "".join(full_reply))

        yield f"data: {json.dumps({'type': 'done', 'session_id': session_id}, ensure_ascii=False)}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


async def _stream_empty(message: str) -> AsyncGenerator[str, None]:
    yield json.dumps({"type": "meta", "session_id": "", "mode": "mock"}) + "\n"
    yield json.dumps({"type": "token", "content": "", "mode": "mock"}) + "\n"
    yield json.dumps({"type": "done", "session_id": ""}) + "\n"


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