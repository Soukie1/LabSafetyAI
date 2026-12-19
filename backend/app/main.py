from __future__ import annotations

import io
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import APP_NAME, FRONTEND_DIST, VERSION
from .qa import AppRuntime


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    conversation_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=8)


class DocumentCreate(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    category: str = Field(default="补充资料", max_length=24)
    content: str = Field(min_length=1, max_length=20000)
    source: str | None = Field(default=None, max_length=120)


class FeedbackRequest(BaseModel):
    rating: Literal[-1, 0, 1]


def _read_upload(filename: str, data: bytes) -> str:
    suffix = Path(filename or "").suffix.lower()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件不能超过 5 MB")
    try:
        if suffix in {".txt", ".md", ".markdown"}:
            for encoding in ("utf-8-sig", "utf-8", "gb18030"):
                try:
                    return data.decode(encoding)
                except UnicodeDecodeError:
                    continue
            raise ValueError("无法识别文本编码")
        if suffix == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            return "\n\n".join((page.extract_text() or "") for page in reader.pages)
        if suffix == ".docx":
            from docx import Document

            document = Document(io.BytesIO(data))
            return "\n".join(p.text for p in document.paragraphs if p.text.strip())
        raise ValueError("仅支持 .txt、.md、.pdf 或 .docx 文件")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"文件解析失败：{exc}") from exc


def create_app(runtime: AppRuntime | None = None) -> FastAPI:
    runtime = runtime or AppRuntime()
    app = FastAPI(
        title=APP_NAME,
        version=VERSION,
        description="知识图谱 + 混合检索增强生成（RAG）的高校实验室安全智能问答系统 API",
    )
    app.state.runtime = runtime
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "name": APP_NAME, "version": VERSION}

    @app.get("/api/system")
    def system() -> dict:
        return runtime.system_info()

    @app.get("/api/quick-questions")
    def quick_questions() -> dict:
        return {"items": runtime.quick_questions()}

    @app.post("/api/ask")
    def ask(payload: AskRequest) -> dict:
        try:
            return runtime.ask(payload.question, payload.conversation_id, payload.top_k)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/conversations")
    def conversations(limit: int = Query(default=30, ge=1, le=100)) -> dict:
        return {"items": runtime.db.list_conversations(limit)}

    @app.get("/api/conversations/{conversation_id}")
    def conversation_detail(conversation_id: str) -> dict:
        history = runtime.get_history(conversation_id)
        if not history:
            raise HTTPException(status_code=404, detail="会话不存在")
        return history

    @app.delete("/api/conversations/{conversation_id}")
    def delete_conversation(conversation_id: str) -> dict:
        if not runtime.db.delete_conversation(conversation_id):
            raise HTTPException(status_code=404, detail="会话不存在")
        return {"deleted": True, "conversation_id": conversation_id}

    @app.post("/api/messages/{message_id}/feedback")
    def feedback(message_id: int, payload: FeedbackRequest) -> dict:
        updated = runtime.db.set_feedback(message_id, payload.rating)
        if not updated:
            raise HTTPException(status_code=404, detail="回答消息不存在")
        return updated

    @app.get("/api/documents")
    def documents() -> dict:
        items = runtime.corpus.list_documents()
        return {"items": items, "total": len(items), "categories": runtime.corpus.categories()}

    @app.get("/api/documents/{doc_id}")
    def document_detail(doc_id: str) -> dict:
        doc = runtime.corpus.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="文档不存在")
        return doc

    @app.post("/api/documents")
    def add_document(payload: DocumentCreate) -> dict:
        try:
            doc = runtime.add_document(payload.title, payload.category, payload.content, payload.source)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"document": doc, "message": "文档已加入知识库并完成索引重建"}

    @app.post("/api/documents/upload")
    async def upload_document(
        file: Annotated[UploadFile, File()],
        title: Annotated[str | None, Form()] = None,
        category: Annotated[str, Form()] = "补充资料",
        source: Annotated[str | None, Form()] = None,
    ) -> dict:
        data = await file.read()
        content = _read_upload(file.filename or "", data).strip()
        if not content:
            raise HTTPException(status_code=400, detail="未能从文件中提取到文字内容")
        final_title = (title or Path(file.filename or "补充资料").stem).strip()
        try:
            doc = runtime.add_document(final_title, category, content, source or f"管理员上传：{file.filename}")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"document": doc, "message": "文件已解析并加入知识库"}

    @app.delete("/api/documents/{doc_id}")
    def delete_document(doc_id: str) -> dict:
        result = runtime.delete_document(doc_id)
        if result == "not_found":
            raise HTTPException(status_code=404, detail="文档不存在")
        if result == "protected":
            raise HTTPException(status_code=403, detail="内置演示语料受保护，不能删除")
        return {"deleted": True, "doc_id": doc_id, "message": "文档已删除并重建检索索引"}

    @app.get("/api/graph")
    def graph(include_derived: bool = False) -> dict:
        return runtime.graph.graph_payload(include_derived=include_derived)

    @app.get("/api/graph/stats")
    def graph_stats() -> dict:
        return runtime.graph.stats()

    @app.get("/api/graph/nodes/{node_id}")
    def graph_node(node_id: str) -> dict:
        details = runtime.graph.node_details(node_id)
        if not details:
            raise HTTPException(status_code=404, detail="图谱节点不存在")
        return details

    @app.get("/api/overview")
    def overview() -> dict:
        return runtime.overview()

    if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
        assets_dir = FRONTEND_DIST / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse(status_code=404, content={"detail": "接口不存在"})
            candidate = (FRONTEND_DIST / full_path).resolve()
            if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
                return FileResponse(str(candidate))
            return FileResponse(str(FRONTEND_DIST / "index.html"))
    else:

        @app.get("/", include_in_schema=False)
        def root() -> dict:
            return {
                "name": APP_NAME,
                "version": VERSION,
                "message": "后端已启动。前端尚未构建：请在 frontend 目录执行 npm install && npm run build。",
                "docs": "/docs",
            }

    return app


app = create_app()
