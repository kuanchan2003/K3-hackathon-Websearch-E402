from __future__ import annotations

import json
from functools import partial
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .config import BASE_DIR, settings
from .database import db, init_db
from .ingestion import IngestionError, ingest_pdf_bytes, seed_demo_documents
from .orchestrator import handle_consent, handle_query
from .schemas import (
    ConsentDecision,
    CrawledSourceInput,
    QueryResponse,
    TutorQuery,
)
from .web_ingestion import CrawledContentError, ingest_crawled_content


app = FastAPI(
    title="VLearn Deep Dive API",
    version=settings.app_version,
    description=(
        "Local-first RAG từ PDF và nội dung web đã crawl; "
        "live Web Search có kiểm soát."
    ),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-User-Id"],
)


@app.on_event("startup")
def startup() -> None:
    init_db()


def _user_id(x_user_id: str | None) -> str:
    return (x_user_id or "demo_student").strip()[:120]


@app.get("/api/v1/health")
def health() -> dict:
    return {
        "status": "ok",
        "version": settings.app_version,
        "ai_enabled": settings.ai_enabled,
        "ai_provider": "openrouter",
        "ai_model": settings.openrouter_model,
        "dense_retrieval_enabled": settings.dense_retrieval_enabled,
        "embedding_model": (
            settings.embedding_model
            if settings.dense_retrieval_enabled
            else None
        ),
        "web_search_enabled": settings.web_search_enabled
        and not settings.web_search_kill_switch,
        "web_search_kill_switch": settings.web_search_kill_switch,
        "web_search_engine": settings.web_search_engine,
        "web_search_max_results": settings.web_search_max_results,
        "openrouter_data_collection": settings.openrouter_data_collection,
        "scrapingbee_enabled": settings.scrapingbee_enabled,
        "scrapingbee_required": settings.scrapingbee_required,
    }


@app.get("/api/v1/courses/{course_id}/crawled-sources")
def list_crawled_sources(
    course_id: str,
    x_user_id: Annotated[str | None, Header()] = None,
) -> dict:
    if course_id not in settings.allowed_courses:
        raise HTTPException(status_code=403, detail="Không có quyền truy cập khóa học.")
    with db() as connection:
        rows = connection.execute(
            """
            SELECT s.source_id, s.course_id, s.url, s.title, s.content_version,
                   s.language, s.published_at, s.crawled_at, s.authority_score,
                   s.status, s.created_at, s.updated_at,
                   COUNT(c.chunk_id) AS indexed_chunks
            FROM crawled_sources s
            LEFT JOIN crawled_chunks c ON c.source_id = s.source_id
            WHERE s.course_id = ?
            GROUP BY s.source_id
            ORDER BY s.updated_at DESC
            """,
            (course_id,),
        ).fetchall()
    return {
        "sources": [dict(row) for row in rows],
        "user_id": _user_id(x_user_id),
    }


@app.post("/api/v1/courses/{course_id}/crawled-sources", status_code=201)
async def add_crawled_source(
    course_id: str,
    payload: CrawledSourceInput,
    x_user_id: Annotated[str | None, Header()] = None,
) -> dict:
    del x_user_id
    try:
        return await run_in_threadpool(
            partial(
                ingest_crawled_content,
                course_id=course_id,
                url=str(payload.url),
                title=payload.title,
                content=payload.content,
                crawled_at=(
                    payload.crawled_at.isoformat()
                    if payload.crawled_at
                    else None
                ),
                published_at=(
                    payload.published_at.isoformat()
                    if payload.published_at
                    else None
                ),
                language=payload.language,
                authority_score=payload.authority_score,
            )
        )
    except CrawledContentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/documents")
def list_documents(
    course_id: str = "course_ai_01",
    x_user_id: Annotated[str | None, Header()] = None,
) -> dict:
    if course_id not in settings.allowed_courses:
        raise HTTPException(status_code=403, detail="Không có quyền truy cập khóa học.")
    with db() as connection:
        rows = connection.execute(
            """
            SELECT document_id, course_id, module_id, lesson_id, file_name,
                   file_version, content_version, pdf_type, extraction_method,
                   extraction_status, index_status, page_count, indexed_chunks,
                   quality_score, affected_pages, created_at, updated_at
            FROM course_documents
            WHERE course_id = ? AND active = 1
            ORDER BY created_at DESC
            """,
            (course_id,),
        ).fetchall()
    documents = []
    for row in rows:
        item = dict(row)
        item["affected_pages"] = json.loads(item["affected_pages"] or "[]")
        documents.append(item)
    return {"documents": documents, "user_id": _user_id(x_user_id)}


@app.post("/api/v1/courses/{course_id}/documents", status_code=201)
async def upload_document(
    course_id: str,
    file: Annotated[UploadFile, File()],
    lesson_id: Annotated[str | None, Form()] = None,
    module_id: Annotated[str | None, Form()] = None,
    is_official_course_content: Annotated[bool, Form()] = True,
    x_user_id: Annotated[str | None, Header()] = None,
) -> dict:
    del x_user_id
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if file.size is not None and file.size > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"PDF vượt quá giới hạn {settings.max_upload_mb} MB.",
        )
    try:
        data = await file.read(max_bytes + 1)
        result = await run_in_threadpool(
            partial(
                ingest_pdf_bytes,
                data,
                file.filename or "document.pdf",
                course_id=course_id,
                lesson_id=lesson_id,
                module_id=module_id,
                is_official=is_official_course_content,
            )
        )
        return result
    except IngestionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/demo/seed")
def seed_demo(x_user_id: Annotated[str | None, Header()] = None) -> dict:
    del x_user_id
    try:
        return {"documents": seed_demo_documents()}
    except IngestionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/documents/{document_id}/status")
def document_status(document_id: str) -> dict:
    with db() as connection:
        row = connection.execute(
            "SELECT * FROM course_documents WHERE document_id = ?", (document_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    result = dict(row)
    result["affected_pages"] = json.loads(result["affected_pages"] or "[]")
    result.pop("file_path", None)
    result.pop("file_hash", None)
    return result


@app.get("/api/v1/documents/{document_id}/file")
def document_file(document_id: str, course_id: str = "course_ai_01") -> FileResponse:
    with db() as connection:
        row = connection.execute(
            """
            SELECT file_path, file_name FROM course_documents
            WHERE document_id = ? AND course_id = ? AND active = 1
            """,
            (document_id, course_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    path = Path(row["file_path"]).resolve()
    if settings.pdf_dir.resolve() not in path.parents or not path.exists():
        raise HTTPException(status_code=404, detail="File PDF không khả dụng.")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=row["file_name"],
        content_disposition_type="inline",
    )


@app.post("/api/v1/tutor/query", response_model=QueryResponse)
def tutor_query(
    payload: TutorQuery,
    x_user_id: Annotated[str | None, Header()] = None,
) -> dict:
    return handle_query(payload, _user_id(x_user_id))


@app.post("/api/v1/tutor/web-consent", response_model=QueryResponse)
def web_consent(
    payload: ConsentDecision,
    x_user_id: Annotated[str | None, Header()] = None,
) -> dict:
    return handle_consent(payload, _user_id(x_user_id))


@app.get("/api/v1/tutor/web-search/{request_id}")
def web_search_status(
    request_id: str,
    x_user_id: Annotated[str | None, Header()] = None,
) -> dict:
    user_id = _user_id(x_user_id)
    with db() as connection:
        row = connection.execute(
            """
            SELECT r.run_id, r.request_id, r.status, r.provider, r.engine,
                   r.model, r.tool_calls, r.result_count, r.citation_count,
                   r.input_tokens, r.output_tokens, r.redaction_count,
                   r.fetch_provider, r.fetch_count, r.fetch_success_count,
                   r.fetch_credits, r.fetch_cost_unknown_count,
                   r.latency_ms, r.error_code,
                   r.started_at, r.completed_at
            FROM web_search_runs r
            JOIN tutor_requests t ON t.request_id = r.request_id
            WHERE r.request_id = ? AND t.user_id = ?
            """,
            (request_id, user_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lượt Web Search.")
    return dict(row)


@app.get("/api/v1/metrics")
def metrics() -> dict:
    with db() as connection:
        document_count = connection.execute(
            "SELECT COUNT(*) FROM course_documents WHERE active = 1"
        ).fetchone()[0]
        chunk_count = connection.execute(
            "SELECT COUNT(*) FROM document_chunks"
        ).fetchone()[0]
        crawled_source_count = connection.execute(
            "SELECT COUNT(*) FROM crawled_sources WHERE status = 'ACTIVE'"
        ).fetchone()[0]
        crawled_chunk_count = connection.execute(
            "SELECT COUNT(*) FROM crawled_chunks"
        ).fetchone()[0]
        request_count = connection.execute(
            "SELECT COUNT(*) FROM tutor_requests"
        ).fetchone()[0]
        statuses = {
            row["scope_status"]: row["count"]
            for row in connection.execute(
                """
                SELECT scope_status, COUNT(*) AS count FROM tutor_requests
                GROUP BY scope_status
                """
            ).fetchall()
        }
        answer_modes = {
            row["answer_mode"]: row["count"]
            for row in connection.execute(
                """
                SELECT answer_mode, COUNT(*) AS count FROM tutor_requests
                WHERE answer_mode IS NOT NULL
                GROUP BY answer_mode
                """
            ).fetchall()
        }
        consent_count = connection.execute(
            "SELECT COUNT(*) FROM web_consents WHERE status = 'granted'"
        ).fetchone()[0]
        web_search_run_count = connection.execute(
            "SELECT COUNT(*) FROM web_search_runs"
        ).fetchone()[0]
        web_search_statuses = {
            row["status"]: row["count"]
            for row in connection.execute(
                """
                SELECT status, COUNT(*) AS count FROM web_search_runs
                GROUP BY status
                """
            ).fetchall()
        }
        web_search_tool_calls = connection.execute(
            "SELECT COALESCE(SUM(tool_calls), 0) FROM web_search_runs"
        ).fetchone()[0]
        web_fetches = connection.execute(
            """
            SELECT COALESCE(SUM(fetch_count), 0),
                   COALESCE(SUM(fetch_success_count), 0),
                   COALESCE(SUM(fetch_credits), 0),
                   COALESCE(SUM(fetch_cost_unknown_count), 0)
            FROM web_search_runs
            """
        ).fetchone()
    return {
        "documents": document_count,
        "chunks": chunk_count,
        "crawled_sources": crawled_source_count,
        "crawled_chunks": crawled_chunk_count,
        "requests": request_count,
        "scope_statuses": statuses,
        "answer_modes": answer_modes,
        "consents_granted": consent_count,
        "web_search_runs": {
            "total": web_search_run_count,
            "statuses": web_search_statuses,
            "tool_calls": web_search_tool_calls,
            "page_fetches": web_fetches[0],
            "page_fetch_successes": web_fetches[1],
            "scrapingbee_credits": web_fetches[2],
            "scrapingbee_unknown_costs": web_fetches[3],
        },
    }


@app.get("/api/v1/audit")
def audit_log(limit: int = 50) -> dict:
    safe_limit = min(max(limit, 1), 200)
    with db() as connection:
        rows = connection.execute(
            """
            SELECT id, request_id, event_type, stage, status, detail, created_at
            FROM audit_logs ORDER BY id DESC LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
    events = []
    for row in rows:
        event = dict(row)
        event["detail"] = json.loads(event["detail"] or "{}")
        events.append(event)
    return {"events": events}


frontend_source_dir = BASE_DIR / "frontend"
frontend_dist_dir = frontend_source_dir / "dist"
frontend_dir = (
    frontend_dist_dir
    if (frontend_dist_dir / "index.html").exists()
    else frontend_source_dir
)
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
