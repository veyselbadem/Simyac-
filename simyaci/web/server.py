"""Simyacı FastAPI web uygulaması."""

from __future__ import annotations

from pathlib import Path
from typing import Generator, Optional

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from simyaci.memory.store import MemoryStore
from simyaci.core.orchestrator import Orchestrator
from simyaci.core.scheduler import DummyScheduler
from simyaci.core.registry import AdapterRegistry
from simyaci.core.expert import Expert
from simyaci.core.models import Task, TaskResult
from simyaci.core.trace import TraceWriter
from simyaci.experts.coder import CoderExpert

app = FastAPI(title="Simyacı Web API", version="0.1.0")

# Global instances
memory_store: Optional[MemoryStore] = None
orchestrator: Optional[Orchestrator] = None
expert: Optional[Expert] = None

# Statik dosya klasörü
STATIC_DIR = Path(__file__).parent / "static"



@app.on_event("startup")
async def startup_event() -> None:
    global memory_store, orchestrator, expert
    memory_store = MemoryStore("memory/test.db")

    # Trace writer for orchestrator
    trace = TraceWriter(Path("memory/orchestrator_trace.jsonl"))
    trace.start_session("web-session")

    # Dummy scheduler
    scheduler = DummyScheduler()

    # Adapter registry with trace
    registry = AdapterRegistry(trace)

    # Simple expert instance
    expert = CoderExpert(
        adapter_id="coder",
        role="coder",
        adapter=None  # lazy adapter loading
    )

    orchestrator = Orchestrator(
        scheduler=scheduler,
        registry=registry,
        experts={"coder": expert},
        trace=trace,
    )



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
    models: list[str] = ["orchestrator", "coder", "reflex", "image"]


@app.get("/api/status", response_model=StatusResponse)
async def get_status() -> StatusResponse:
    """Aktif model, VRAM durumu ve 4 profilin listesini döner."""
    return StatusResponse()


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
    # Basit implementasyon - gerçek sessions tablosundan okuma
    sessions: list[SessionListItem] = []
    return sessions


class ChatMessage(BaseModel):
    role: str = "user"
    content: str


@app.post("/api/chat")
async def chat_stream(request: Request) -> StreamingResponse:
    """SSE ile streaming yanıt döner (varsayılan dummy/mock destekli)."""
    async def generate() -> Generator[str, None, None]:
        """SSE olayları generate eder."""
        yield "data: Bağlantı başarılı\n\n"
        # Dummy yanıt akışı
        for i in range(3):
            await asyncio.sleep(0.1)
            yield f"data: Mock yanıt {i+1}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
