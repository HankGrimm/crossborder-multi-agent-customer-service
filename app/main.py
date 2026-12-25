"""FastAPI entry point.

Run:  uvicorn app.main:app --reload --port 8000
Then open http://127.0.0.1:8000/ for the chat UI.
No API key is required; see .env.example for the optional LLM hook.
"""
from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .graph import SupportService
from .llm import llm_enabled, llm_status

STATIC_DIR = Path(__file__).parent / "static"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    user_id: str = "user-1001"
    thread_id: str | None = None


class ResumeRequest(BaseModel):
    thread_id: str
    approved: bool


def create_app(db_path: str | None = None) -> FastAPI:
    service = SupportService(db_path=db_path)
    app = FastAPI(
        title="Cross-border Multi-Agent Customer Service",
        description="LangGraph supervisor + specialist agents, hybrid RAG, "
                    "human approval before business writes. Thesis MVP.",
        version="0.1.0",
    )
    app.state.service = service

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health")
    @app.get("/api/status")
    def health() -> dict:
        return {
            "status": "ok",
            "knowledge_entries": len(service.retriever.entries),
            "agents": ["supervisor", "product", "order", "logistics",
                       "aftersales", "human_review"],
            "llm_enabled": llm_enabled(),
            "llm": llm_status(),
        }

    @app.post("/chat")
    def chat(req: ChatRequest) -> dict:
        thread_id = req.thread_id or uuid.uuid4().hex[:16]
        return service.chat(req.message, req.user_id, thread_id)

    @app.post("/chat/resume")
    def chat_resume(req: ResumeRequest) -> dict:
        return service.resume(req.thread_id, req.approved)

    @app.get("/knowledge/search")
    def knowledge_search(q: str = Query(min_length=1),
                         lang: str | None = None,
                         k: int = Query(default=5, ge=1, le=20)) -> dict:
        results = service.retriever.search(q, language=lang, top_k=k)
        return {"query": q, "confidence": service.retriever.confidence(results),
                "results": results}

    @app.get("/admin/tickets")
    def admin_tickets() -> dict:
        return {"tickets": service.db.list_tickets()}

    @app.get("/admin/sessions")
    def admin_sessions() -> dict:
        return {"sessions": list(service.sessions.values())}

    @app.get("/admin/products")
    def admin_products() -> dict:
        return {"products": service.db.list_products()}

    return app


app = create_app()

if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
