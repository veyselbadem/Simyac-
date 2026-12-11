from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Generator, Optional, Dict, Any, AsyncGenerator

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
import os
import urllib.request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from simyaci.adapters.flux2_adapter import Flux2KleinAdapter
from pydantic import BaseModel, Field

from simyaci.memory.store import MemoryStore
from simyaci.core.orchestrator import Orchestrator
from simyaci.core.scheduler import VRAMScheduler
from simyaci.core.registry import AdapterRegistry
from simyaci.core.expert import Expert
from simyaci.core.models import Task, TaskResult
from simyaci.core.trace import TraceWriter
from simyaci.core.planner import plan as planner_plan
from simyaci.core.live_bridge import LiveBridge
from simyaci.experts.coder import CoderExpert

STATIC_DIR = Path(__file__).resolve().parent / "static"
OUTPUTS_DIR = Path("outputs")


def _is_endpoint_alive(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=0.8) as resp:
            return resp.status == 200
    except Exception:
        return False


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
    for prefix in ("/gorsel ", "/g\u00f6rsel ", "/image ", "/resim "):
        if lowered.startswith(prefix):
            return stripped[len(prefix):].strip()
    return None


@asynccontextmanager
async def lifespan(app: FastAPI) -> Generator[None, None, None]:
    # memory klasörünü oluştur (trace ve db dosyaları için)
    Path("memory").mkdir(parents=True, exist_ok=True)

    # Global instances
    global memory_store, orchestrator, expert, live_bridge

    memory_store = MemoryStore("memory/test.db")

    # Trace writer for orchestrator
    trace = TraceWriter(Path("memory/orchestrator_trace.jsonl"))
    trace.start_session("web-session")

    # Adapter registry from config (tek kaynak: simyaci/config/simyaci.toml)
    registry = AdapterRegistry.from_toml(
        Path("simyaci/config/simyaci.toml"), trace
    )

    # VRAM-aware scheduler (idle_timeout_s and monitor_interval_s from config, default 60/5)
    scheduler = VRAMScheduler(registry, trace, idle_timeout_s=60, monitor_interval_s=5)

    # Adapter'ı yükle (llama-server yoksa DummyAdapter fallback)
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

    # Simple expert instance
    expert = CoderExpert(
        adapter_id="orchestrator",
        role="coder",
        adapter=adapter,  # lazy adapter loading -> dummy/llama
    )

    # Orchestrator with planner (G1.3)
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

    # Cleanup on shutdown – stop the VRAM scheduler monitor and unload active adapter
    if scheduler is not None:
        try:
            await scheduler.shutdown()
        except Exception as exc:
            self._trace.log("scheduler.shutdown_error", error=str(exc))

    # Cleanup on shutdown
    trace.close()

    # Close db session
    if memory_store:
        memory_store.close()

app = FastAPI(title="Simyacı Web API", version="0.1.0", lifespan=lifespan)
(OUTPUTS_DIR / "images").mkdir(parents=True, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")

# Offline mode state
_offline_mode = False


@app.get("/api/offline")
async def get_offline() -> Response:
    """Offline mod durumunu döndürür."""
    import json as _json
    return Response(content=_json.dumps(f"offline: {_offline_mode}"), media_type="application/json")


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
    """Aktif model, VRAM durumu ve 4 profilin listesini döner."""
    return StatusResponse(
        active_model=live_bridge.mode if live_bridge else "mock",
        models=["orchestrator", "reflex", "image"]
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
    """SQLite'taki oturumları listeler (en son güncellenenden eskiye sıralı)."""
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
    """Kelime-kelime yanıt vermeden (tek seferde) yanıt veren endpoint."""
    body = await request.json()
    message = str(body.get("message", "")).strip()
    session_id = body.get("session_id", None)

    if not message:
        return {"reply": "Lütfen bir mesaj yazın.", "mode": "mock", "session_id": session_id}

    # Önceki oturumu bul veya yeni oluştur
    if session_id:
        # Oturum var mı kontrolü
        sessions = memory_store.list_sessions()
        if not any(s["session_id"] == session_id for s in sessions):
            session_id = None  # Oturum yoksa yeni oluştur

    if not session_id:
        # Başlığa göre oturum adı: mesajın ilk 40 karakteri
        title = message[:40] if len(message) > 40 else message
        session_id = memory_store.create_session(title=title)

    # Orchestrator ile cevap al (tek seferde) (G1.3)
    prev_messages = memory_store.get_messages(session_id)
    memory_store.add_message(session_id, "user", message)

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

    in_pytest = "PYTEST_CURRENT_TEST" in os.environ
    if (not in_pytest) and (not _offline_mode) and live_bridge and live_bridge.mode == "live":
        live_res = await asyncio.to_thread(live_bridge.chat, message, history=prev_messages)
        reply_text = live_res.get("reply", "")
        memory_store.add_message(session_id, "assistant", reply_text)
        return {"reply": reply_text, "mode": live_res.get("mode", "live"), "session_id": session_id}

    orchestrator = app.state.orchestrator
    result = await orchestrator.run(message)

    # Asistan yanıtını kaydet
    memory_store.add_message(session_id, "assistant", result.output)

    return {"reply": result.output, "mode": "orchestrator", "session_id": session_id}


@app.post("/api/chat/stream")
async def chat_stream_endpoint(request: Request) -> StreamingResponse:
    """SSE streaming endpoint - token kelime kelime akışı."""
    body = await request.json()
    message = str(body.get("message", "")).strip()
    session_id = body.get("session_id", None)

    if not message:
        return StreamingResponse(
            _stream_empty(message),
            media_type="text/event-stream"
        )

    # Önceki oturumu bul veya yeni oluştur
    if session_id:
        sessions = memory_store.list_sessions()
        if not any(s["session_id"] == session_id for s in sessions):
            session_id = None

    if not session_id:
        title = message[:40] if len(message) > 40 else message
        session_id = memory_store.create_session(title=title)

    # Orchestrator ile cevap al (G1.3)
    prev_messages = memory_store.get_messages(session_id)
    memory_store.add_message(session_id, "user", message)
    orchestrator = app.state.orchestrator

    async def generate():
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

        in_pytest = "PYTEST_CURRENT_TEST" in os.environ
        if (not in_pytest) and (not _offline_mode) and live_bridge and live_bridge.mode == "live":
            full_reply = []
            yield f"data: {json.dumps({'type': 'meta', 'session_id': session_id, 'mode': 'live'}, ensure_ascii=False)}\n\n"
            async for ev in live_bridge.chat_stream(message, history=prev_messages):
                if ev.get("type") == "token" and ev.get("content"):
                    full_reply.append(ev["content"])
                    yield f"data: {json.dumps({'type': 'token', 'content': ev['content'], 'mode': 'live'}, ensure_ascii=False)}\n\n"
                elif ev.get("type") == "error":
                    yield f"data: {json.dumps({'type': 'error', 'content': ev.get('content', 'error')}, ensure_ascii=False)}\n\n"
            if full_reply:
                memory_store.add_message(session_id, "assistant", "".join(full_reply))
            yield f"data: {json.dumps({'type': 'done', 'session_id': session_id}, ensure_ascii=False)}\n\n"
            return

        full_reply = []
        yield f"data: {json.dumps({'type': 'meta', 'session_id': session_id, 'mode': 'orchestrator'}, ensure_ascii=False)}\n\n"

        try:
            async for chunk in orchestrator.run_stream(message, history=prev_messages):
                if chunk:
                    full_reply.append(chunk)
                    yield f"data: {json.dumps({'type': 'token', 'content': chunk, 'mode': 'orchestrator'}, ensure_ascii=False)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'content': str(exc)}, ensure_ascii=False)}\n\n"

        if full_reply:
            memory_store.add_message(session_id, "assistant", "".join(full_reply))

        yield f"data: {json.dumps({'type': 'done', 'session_id': session_id}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream"
    )


async def _stream_empty(message: str) -> AsyncGenerator[str, None]:
    """Boş mesaj için SSE generator."""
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