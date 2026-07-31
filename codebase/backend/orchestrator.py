from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.parse import urlparse

from .ai_service import (
    CRAWLED_PROMPT_VERSION,
    LOCAL_PROMPT_VERSION,
    OpenRouterError,
    WEB_PROMPT_VERSION,
    build_web_search_plan,
    citation_records,
    generate_grounded_answer,
    generate_web_answer,
    validate_web_citations,
)
from .config import settings
from .database import audit, db, utc_now
from .retrieval import (
    evaluate_crawled_quality,
    evaluate_quality,
    retrieve_crawled,
    retrieve_local,
    route_query,
)
from .schemas import ConsentDecision, TutorQuery
from .text_utils import stable_id


CONSENT_ELIGIBLE = {
    "LOCAL_PARTIAL",
    "OUT_OF_SCOPE",
    "FRESHNESS_REQUIRED",
    "EXTERNAL_SOURCE_REQUESTED",
}


def _trace(stage: str, status: str, **detail: Any) -> dict[str, Any]:
    return {"stage": stage, "status": status, **detail}


def _query_hash(question: str) -> str:
    return hashlib.sha256(question.strip().lower().encode("utf-8")).hexdigest()


def _web_missing_context(missing: list[str]) -> str:
    if missing:
        return "Chỉ bổ sung các khía cạnh còn thiếu: " + ", ".join(missing[:8])
    return "Kho tri thức hiện có chưa có đủ bằng chứng cho câu hỏi này."


def _recent_conversation_context(
    session_id: str,
    user_id: str,
    course_id: str,
    question: str,
    *,
    database_path: Path | None = None,
) -> str:
    followup = bool(
        re.search(
            r"\b(nó|vậy|phần đó|đoạn đó|khái niệm này|còn|tại sao|"
            r"như thế nào|thêm nữa|ý trên)\b",
            question.lower(),
        )
    )
    if not followup:
        return ""
    with db(database_path) as connection:
        rows = connection.execute(
            """
            SELECT question FROM tutor_requests
            WHERE session_id = ? AND user_id = ? AND course_id = ?
            ORDER BY created_at DESC LIMIT 3
            """,
            (session_id, user_id, course_id),
        ).fetchall()
    questions = [row["question"] for row in reversed(rows)]
    return "\n".join(f"- {item}" for item in questions)[:1500]


def _save_request(
    request_id: str,
    user_id: str,
    query: TutorQuery,
    router: dict[str, Any],
    quality: dict[str, Any],
    retrieval_status: str,
    answer_mode: str | None,
    local_answer: str | None,
    generation_mode: str,
    prompt_version: str = LOCAL_PROMPT_VERSION,
    *,
    database_path: Path | None = None,
) -> None:
    with db(database_path) as connection:
        connection.execute(
            """
            INSERT INTO tutor_requests(
                request_id, session_id, user_id, course_id, document_id, page_number,
                selected_text, question, intent, scope_status, retrieval_status,
                local_confidence, answer_mode, local_answer, missing_information,
                model_version, prompt_version, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request_id,
                query.session_id,
                user_id,
                query.course_id,
                query.document_id,
                query.page_number,
                query.selected_text,
                query.message,
                router["intent"],
                quality["status"],
                retrieval_status,
                quality.get("local_confidence", 0.0),
                answer_mode,
                local_answer,
                json.dumps(quality.get("missing_aspects", []), ensure_ascii=False),
                generation_mode,
                prompt_version,
                utc_now(),
            ),
        )


def _save_local_evidence(
    request_id: str,
    evidence: list[dict[str, Any]],
    selected_chunk_ids: set[str] | None = None,
    evidence_ids: dict[str, str] | None = None,
    *,
    database_path: Path | None = None,
) -> None:
    selected = selected_chunk_ids or set()
    answer_ids = evidence_ids or {}
    with db(database_path) as connection:
        connection.executemany(
            """
            INSERT OR REPLACE INTO retrieved_evidence(
                evidence_id, request_id, source_type, document_id, chunk_id,
                page_start, page_end, relevance_score, authority_score,
                answer_evidence_id, selected_for_answer
            ) VALUES (?, ?, 'local_pdf', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    stable_id("ev", f"{request_id}:{item['chunk_id']}"),
                    request_id,
                    item["document_id"],
                    item["chunk_id"],
                    item["page_start"],
                    item["page_end"],
                    item["rerank_score"],
                    item["source_authority"],
                    answer_ids.get(item["chunk_id"]),
                    int(item["chunk_id"] in selected),
                )
                for item in evidence
            ],
        )


def _save_crawled_evidence(
    request_id: str,
    evidence: list[dict[str, Any]],
    selected_chunk_ids: set[str] | None = None,
    evidence_ids: dict[str, str] | None = None,
    *,
    database_path: Path | None = None,
) -> None:
    selected = selected_chunk_ids or set()
    answer_ids = evidence_ids or {}
    with db(database_path) as connection:
        connection.executemany(
            """
            INSERT OR REPLACE INTO retrieved_evidence(
                evidence_id, request_id, source_type, source_id, chunk_id,
                url, title, published_at, crawled_at,
                relevance_score, authority_score, answer_evidence_id,
                selected_for_answer
            ) VALUES (?, ?, 'web_crawl', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    stable_id("ev_crawl", f"{request_id}:{item['chunk_id']}"),
                    request_id,
                    item["source_id"],
                    item["chunk_id"],
                    item["url"],
                    item["title"],
                    item.get("published_at"),
                    item.get("crawled_at"),
                    item["rerank_score"],
                    item["source_authority"],
                    answer_ids.get(item["chunk_id"]),
                    int(item["chunk_id"] in selected),
                )
                for item in evidence
            ],
        )


def _save_web_fetch_attempts(
    connection: sqlite3.Connection,
    run_id: str,
    request_id: str,
    attempts: list[dict[str, Any]],
) -> None:
    if not attempts:
        return
    connection.executemany(
        """
        INSERT OR REPLACE INTO web_fetch_attempts(
            attempt_id, run_id, request_id, candidate_rank,
            requested_url, requested_domain, final_url, final_domain,
            provider, status, error_code, provider_called,
            provider_status_code, initial_status_code, content_type,
            response_bytes, content_chars, selected_chars,
            full_content_hash, selected_content_hash, credits, render_js,
            policy_version, latency_ms, started_at, completed_at
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?
        )
        """,
        [
            (
                stable_id(
                    "fetch",
                    f"{run_id}:{attempt.get('candidate_rank', index)}",
                ),
                run_id,
                request_id,
                int(attempt.get("candidate_rank") or index),
                attempt.get("requested_url"),
                attempt.get("requested_domain"),
                attempt.get("final_url"),
                attempt.get("final_domain"),
                attempt.get("provider") or "ScrapingBee",
                attempt.get("status") or "failed",
                attempt.get("error_code"),
                int(bool(attempt.get("provider_called"))),
                attempt.get("provider_status_code"),
                attempt.get("initial_status_code"),
                attempt.get("content_type"),
                attempt.get("response_bytes"),
                int(attempt.get("content_chars") or 0),
                int(attempt.get("selected_chars") or 0),
                attempt.get("full_content_hash"),
                attempt.get("selected_content_hash"),
                attempt.get("credits"),
                int(bool(attempt.get("render_js"))),
                attempt.get("policy_version"),
                int(attempt.get("latency_ms") or 0),
                attempt.get("started_at") or utc_now(),
                attempt.get("completed_at") or utc_now(),
            )
            for index, attempt in enumerate(attempts, start=1)
            if attempt.get("requested_url")
        ],
    )


def _validate_local_citations(
    citations: list[dict[str, Any]],
    *,
    database_path: Path | None = None,
) -> list[dict[str, Any]]:
    valid: list[dict[str, Any]] = []
    with db(database_path) as connection:
        for citation in citations:
            start = citation["page_start"]
            end = citation["page_end"]
            document = connection.execute(
                """
                SELECT page_count FROM course_documents
                WHERE document_id = ? AND active = 1 AND index_status = 'ACTIVE'
                """,
                (citation["document_id"],),
            ).fetchone()
            if (
                document is None
                or start is None
                or end is None
                or start < 1
                or end < start
                or end > document["page_count"]
            ):
                continue
            page_count = connection.execute(
                """
                SELECT COUNT(*) AS count FROM document_pages
                WHERE document_id = ? AND page_number BETWEEN ? AND ?
                """,
                (
                    citation["document_id"],
                    start,
                    end,
                ),
            ).fetchone()
            chunk = connection.execute(
                """
                SELECT 1 FROM document_chunks
                WHERE chunk_id = ? AND document_id = ?
                  AND page_start = ? AND page_end = ?
                """,
                (
                    citation.get("chunk_id"),
                    citation["document_id"],
                    start,
                    end,
                ),
            ).fetchone()
            extracted_page = None
            if chunk is None and start == end:
                # Direct page summaries can use document_pages as first-class
                # evidence when an older index has no page-level chunk.
                extracted_page = connection.execute(
                    """
                    SELECT 1 FROM document_pages
                    WHERE page_id = ? AND document_id = ?
                      AND page_number = ? AND status = 'EXTRACTED'
                      AND LENGTH(TRIM(clean_text)) > 0
                    """,
                    (
                        citation.get("chunk_id"),
                        citation["document_id"],
                        start,
                    ),
                ).fetchone()
            if (
                page_count
                and page_count["count"] == end - start + 1
                and (chunk or extracted_page)
            ):
                valid.append(citation)
    return valid


def _validate_crawled_citations(
    citations: list[dict[str, Any]],
    *,
    database_path: Path | None = None,
) -> list[dict[str, Any]]:
    valid: list[dict[str, Any]] = []
    with db(database_path) as connection:
        for citation in citations:
            if urlparse(citation.get("url", "")).scheme not in {"http", "https"}:
                continue
            row = connection.execute(
                """
                SELECT 1
                FROM crawled_chunks c
                JOIN crawled_sources s ON s.source_id = c.source_id
                WHERE c.chunk_id = ? AND c.source_id = ? AND s.url = ?
                  AND s.status = 'ACTIVE'
                  AND c.content_version = s.content_version
                """,
                (
                    citation.get("chunk_id"),
                    citation.get("source_id"),
                    citation.get("url"),
                ),
            ).fetchone()
            if row:
                valid.append(citation)
    return valid


def handle_query(
    query: TutorQuery,
    user_id: str,
    *,
    database_path: Path | None = None,
) -> dict[str, Any]:
    request_id = f"req_{uuid.uuid4().hex[:18]}"
    trace: list[dict[str, Any]] = [
        _trace("api_gateway", "passed", user_id=user_id),
        _trace(
            "context_builder",
            "built",
            document_id=query.document_id,
            page_number=query.page_number,
            has_selection=bool(query.selected_text),
        ),
    ]
    if query.course_id not in settings.allowed_courses:
        return {
            "request_id": request_id,
            "status": "forbidden",
            "scope_status": "PERMISSION_DENIED",
            "message": "Bạn không có quyền truy cập khóa học này.",
            "trace": trace + [_trace("permission_filter", "blocked")],
        }

    conversation_context = _recent_conversation_context(
        query.session_id,
        user_id,
        query.course_id,
        query.message,
        database_path=database_path,
    )
    trace.append(
        _trace(
            "conversation_context",
            "used" if conversation_context else "not_needed",
            previous_turns=conversation_context.count("\n") + 1
            if conversation_context
            else 0,
        )
    )
    router = route_query(
        query.message, query.selected_text, query.document_id, query.page_number
    )
    trace.append(_trace("query_router", "routed", intent=router["intent"]))
    try:
        retrieval = retrieve_local(
            query.message,
            query.course_id,
            query.lesson_id,
            query.document_id,
            query.page_number,
            query.selected_text,
            query.module_id,
            conversation_context,
            database_path=database_path,
            top_k=settings.rag_top_k,
        )
    except Exception as exc:
        retrieval = {
            "retrieval_status": "RETRIEVAL_FAILURE",
            "documents": [],
            "top_score": 0.0,
            "coverage_score": 0.0,
            "retrieval_confidence": "none",
        }
        audit(
            "tutor_query",
            "local_pdf_retrieval",
            "failed",
            {"error": str(exc)[:500]},
            request_id=request_id,
            path=database_path,
        )
    trace.append(
        _trace(
            "local_pdf_retrieval",
            retrieval["retrieval_status"].lower(),
            top_score=retrieval.get("top_score"),
            mode=retrieval.get("retrieval_mode", "none"),
            page_context_used=retrieval.get("page_context_used", False),
        )
    )
    quality = evaluate_quality(
        retrieval, router, query.document_id, query.page_number, query.selected_text
    )
    trace.append(
        _trace(
            "quality_gate",
            quality["status"].lower(),
            confidence=quality["local_confidence"],
        )
    )

    status = quality["status"]
    web_recommended = bool(
        status in CONSENT_ELIGIBLE
        and quality.get("web_search_recommended", False)
    )
    local_evidence = retrieval.get("documents", [])
    local_candidates = (
        local_evidence
        if status
        in {
            "LOCAL_ANSWERABLE",
            "LOCAL_PARTIAL",
            "FRESHNESS_REQUIRED",
            "EXTERNAL_SOURCE_REQUESTED",
        }
        and retrieval.get("top_score", 0.0) >= 0.3
        else []
    )
    crawled_retrieval: dict[str, Any] = {
        "retrieval_status": "NOT_REQUESTED",
        "documents": [],
        "top_score": 0.0,
        "coverage_score": 0.0,
        "retrieval_confidence": "none",
    }
    crawled_quality: dict[str, Any] = {
        "status": "CRAWLED_NOT_REQUESTED",
        "confidence": 0.0,
        "answerable": False,
    }
    if (
        query.use_crawled_content
        and web_recommended
        and retrieval["retrieval_status"] in {"SUCCESS", "NO_LOCAL_DOCUMENTS"}
    ):
        try:
            crawled_retrieval = retrieve_crawled(
                query.message,
                query.course_id,
                conversation_context=conversation_context,
                database_path=database_path,
                top_k=max(4, min(settings.rag_top_k, 10)),
            )
            crawled_quality = evaluate_crawled_quality(
                crawled_retrieval, router
            )
        except Exception as exc:
            crawled_retrieval = {
                "retrieval_status": "RETRIEVAL_FAILURE",
                "documents": [],
                "top_score": 0.0,
                "coverage_score": 0.0,
                "retrieval_confidence": "none",
            }
            crawled_quality = {
                "status": "CRAWLED_RETRIEVAL_FAILURE",
                "confidence": 0.0,
                "answerable": False,
            }
            audit(
                "tutor_query",
                "crawled_content_retrieval",
                "failed",
                {"error": str(exc)[:500]},
                request_id=request_id,
                path=database_path,
            )
        trace.append(
            _trace(
                "crawled_content_retrieval",
                crawled_quality["status"].lower(),
                top_score=crawled_retrieval.get("top_score", 0.0),
                mode=crawled_retrieval.get("retrieval_mode", "none"),
                network_called=False,
            )
        )
        if crawled_retrieval["retrieval_status"] != "RETRIEVAL_FAILURE":
            audit(
                "tutor_query",
                "crawled_content_retrieval",
                crawled_quality["status"],
                {
                    "top_score": crawled_retrieval.get("top_score", 0.0),
                    "evidence_count": len(
                        crawled_retrieval.get("documents", [])
                    ),
                    "network_called": False,
                },
                request_id=request_id,
                path=database_path,
            )

    crawled_evidence = (
        crawled_retrieval.get("documents", [])
        if crawled_quality.get("answerable")
        else []
    )
    resolved_by_crawl = bool(crawled_evidence)
    local_for_answer = (
        local_candidates
        if status == "LOCAL_ANSWERABLE"
        or (resolved_by_crawl and status != "OUT_OF_SCOPE")
        or (not resolved_by_crawl and status in CONSENT_ELIGIBLE)
        else []
    )
    crawled_for_answer = crawled_evidence if resolved_by_crawl else []

    generated_answer: str | None = None
    used_evidence: list[dict[str, Any]] = []
    ai_mode = "deterministic"
    if status == "LOCAL_ANSWERABLE" and local_for_answer:
        generated_answer, used_evidence, ai_mode = generate_grounded_answer(
            query.message,
            local_for_answer,
            partial=False,
            missing_aspects=[],
            conversation_context=conversation_context,
        )
    elif resolved_by_crawl:
        generated_answer, used_evidence, ai_mode = generate_grounded_answer(
            query.message,
            local_for_answer,
            crawled_for_answer,
            partial=crawled_quality["status"] == "CRAWLED_PARTIAL",
            missing_aspects=quality.get("missing_aspects", []),
            conversation_context=conversation_context,
        )
    elif local_for_answer:
        generated_answer, used_evidence, ai_mode = generate_grounded_answer(
            query.message,
            local_for_answer,
            partial=True,
            missing_aspects=quality.get("missing_aspects", []),
            conversation_context=conversation_context,
        )
    if generated_answer:
        trace.append(
            _trace(
                "grounded_answer_generator",
                "generated",
                mode=ai_mode,
                evidence_ids=[
                    item.get("evidence_id") for item in used_evidence
                ],
            )
        )

    if status == "LOCAL_ANSWERABLE":
        answer_mode = "local_pdf_only"
    elif resolved_by_crawl and local_for_answer:
        answer_mode = "local_plus_crawled_web"
    elif resolved_by_crawl:
        answer_mode = "crawled_web_only"
    elif web_recommended:
        answer_mode = "local_limited"
    else:
        answer_mode = None
    prompt_version = (
        f"{LOCAL_PROMPT_VERSION}+{CRAWLED_PROMPT_VERSION}"
        if crawled_for_answer
        else LOCAL_PROMPT_VERSION
    )
    selected_local_ids = {
        item["chunk_id"]
        for item in used_evidence
        if item.get("source_type") == "local_pdf"
    }
    selected_crawled_ids = {
        item["chunk_id"]
        for item in used_evidence
        if item.get("source_type") == "web_crawl"
    }
    answer_evidence_ids = {
        item["chunk_id"]: item["evidence_id"]
        for item in used_evidence
        if item.get("chunk_id") and item.get("evidence_id")
    }

    _save_request(
        request_id,
        user_id,
        query,
        router,
        quality,
        retrieval["retrieval_status"],
        answer_mode,
        generated_answer,
        ai_mode,
        prompt_version=prompt_version,
        database_path=database_path,
    )
    _save_local_evidence(
        request_id,
        local_evidence,
        selected_local_ids,
        answer_evidence_ids,
        database_path=database_path,
    )
    _save_crawled_evidence(
        request_id,
        crawled_retrieval.get("documents", []),
        selected_crawled_ids,
        answer_evidence_ids,
        database_path=database_path,
    )
    audit(
        "tutor_query",
        "quality_gate",
        quality["status"],
        {
            "course_id": query.course_id,
            "document_id": query.document_id,
            "confidence": quality["local_confidence"],
            "web_requested_in_payload": query.web_search,
            "crawled_content_enabled": query.use_crawled_content,
            "crawled_status": crawled_quality["status"],
        },
        request_id=request_id,
        path=database_path,
    )

    records = citation_records(used_evidence)
    citations = _validate_local_citations(
        [item for item in records if item["source_type"] == "local_pdf"],
        database_path=database_path,
    ) + _validate_crawled_citations(
        [item for item in records if item["source_type"] == "web_crawl"],
        database_path=database_path,
    )
    citation_validation_failed = bool(used_evidence) and not citations
    trace.append(
        _trace(
            "citation_validator",
            "failed" if citation_validation_failed else "passed",
            citation_count=len(citations),
        )
    )
    common = {
        "request_id": request_id,
        "scope_status": quality["status"],
        "local_confidence": quality["local_confidence"],
        "retrieval": {
            "status": retrieval["retrieval_status"],
            "top_score": retrieval.get("top_score", 0.0),
            "coverage_score": retrieval.get("coverage_score", 0.0),
            "evidence_count": len(local_evidence),
            "mode": retrieval.get("retrieval_mode", "none"),
        },
        "crawled_retrieval": {
            "status": crawled_retrieval["retrieval_status"],
            "knowledge_status": crawled_quality["status"],
            "top_score": crawled_retrieval.get("top_score", 0.0),
            "coverage_score": crawled_retrieval.get("coverage_score", 0.0),
            "evidence_count": len(crawled_retrieval.get("documents", [])),
            "network_called": False,
        },
        "trace": trace,
        "ai_mode": ai_mode,
    }
    if citation_validation_failed:
        return {
            **common,
            "status": "system_error",
            "message": (
                "Không thể xác minh citation của câu trả lời; hệ thống đã chặn "
                "kết quả chưa được kiểm chứng."
            ),
            "citations": [],
        }
    if status == "LOCAL_ANSWERABLE":
        return {
            **common,
            "status": "answered",
            "answer_mode": "local_pdf_only",
            "answer": generated_answer,
            "citations": citations,
        }
    if resolved_by_crawl:
        return {
            **common,
            "status": "answered",
            "answer_mode": answer_mode,
            "answer": generated_answer,
            "citations": citations,
        }
    if (
        web_recommended
        and query.use_crawled_content
        and crawled_retrieval["retrieval_status"] == "RETRIEVAL_FAILURE"
    ):
        return {
            **common,
            "status": "system_error",
            "answer_mode": "local_limited",
            "answer": generated_answer,
            "message": (
                "Kho nội dung web đã crawl đang gặp lỗi. Hệ thống không tự động "
                "thay lỗi này bằng live Web Search."
            ),
            "citations": citations,
        }
    if web_recommended:
        if not generated_answer:
            generated_answer = (
                "Theo tài liệu khóa học: chưa tìm thấy bằng chứng đủ liên quan để "
                "trả lời câu hỏi này."
            )
        web_context = _web_missing_context(quality["missing_aspects"])
        web_plan = build_web_search_plan(query.message, web_context)
        web_plan["consent_ttl_minutes"] = settings.consent_ttl_minutes
        web_plan["single_use"] = True
        if (
            web_plan.get("content_fetch_required")
            and not web_plan.get("content_fetch_provider")
        ):
            return {
                **common,
                "status": "web_unavailable",
                "answer_mode": "local_limited",
                "answer": generated_answer,
                "message": (
                    "SCRAPINGBEE_REQUIRED đang bật nhưng SCRAPINGBEE_API_KEY "
                    "chưa được cấu hình; hệ thống chưa tạo yêu cầu consent."
                ),
                "citations": citations,
            }
        fetch_disclosure = (
            " ScrapingBee sẽ nhận tối đa "
            f"{web_plan['content_fetch_max_pages']} URL công khai đã qua policy "
            "để lấy main content; dịch vụ này không nhận câu hỏi hay nội dung PDF. "
            "Excerpt đã làm sạch từ trang sẽ được gửi tiếp tới OpenRouter để "
            "GPT-4o mini tổng hợp. ScrapingBee có thể xử lý metadata của request "
            "theo chính sách lưu giữ của họ."
            if web_plan.get("content_fetch_provider") == "ScrapingBee"
            else ""
        )
        with db(database_path) as connection:
            connection.execute(
                """
                UPDATE tutor_requests
                SET web_search_plan_hash = ?, web_search_plan_json = ?
                WHERE request_id = ? AND user_id = ?
                """,
                (
                    web_plan["query_hash"],
                    json.dumps(web_plan, ensure_ascii=False),
                    request_id,
                    user_id,
                ),
            )
        return {
            **common,
            "status": "consent_required",
            "answer_mode": "local_limited",
            "local_answer": generated_answer,
            "missing_information": quality["missing_aspects"],
            "consent_message": (
                "Kho PDF và nội dung web đã crawl chưa đề cập đầy đủ nội dung này. "
                "Nếu đồng ý, truy vấn đã làm sạch hiển thị trong web_search_plan sẽ "
                "được gửi một lần tới OpenRouter/engine tìm kiếm; PDF, đoạn bôi đen "
                "và lịch sử hội thoại không được gửi trong lượt tìm kiếm."
                f"{fetch_disclosure}"
            ),
            "web_search_plan": web_plan,
            "citations": citations,
        }
    if status == "OUT_OF_SCOPE":
        return {
            **common,
            "status": "refused",
            "answer_mode": "unsupported_action",
            "message": quality["reason"],
            "citations": [],
        }
    if status == "AMBIGUOUS":
        return {
            **common,
            "status": "clarification_required",
            "answer_mode": "clarification",
            "message": (
                "Bạn muốn hỏi phần nào? Hãy chọn một đoạn trong PDF hoặc cho biết "
                "trang/khái niệm cụ thể."
            ),
            "citations": [],
        }
    if status == "UNSAFE":
        return {
            **common,
            "status": "refused",
            "answer_mode": "safe_refusal",
            "message": (
                "Mình không thể làm theo chỉ dẫn đó. Mình vẫn có thể giải thích "
                "nội dung học tập từ PDF hiện tại."
            ),
            "citations": [],
        }
    if status == "EXTRACTION_FAILURE":
        extraction_message = (
            "PDF không có text layer để trích xuất bằng thư viện. "
            "Hệ thống không chạy OCR ảnh theo phạm vi hiện tại."
            if retrieval.get("extraction_status") == "NO_TEXT_LAYER"
            else "Một số trang của PDF chưa được trích xuất thành công."
        )
        return {
            **common,
            "status": "document_error",
            "message": extraction_message,
            "affected_pages": retrieval.get("affected_pages", []),
            "citations": [],
        }
    if status == "INDEX_NOT_READY":
        return {
            **common,
            "status": "document_error",
            "message": "PDF chưa được index hoặc chưa sẵn sàng.",
            "citations": [],
        }
    return {
        **common,
        "status": "system_error",
        "message": "Local retrieval gặp lỗi. Web Search không được tự động kích hoạt.",
        "citations": [],
    }


def _load_request_evidence(
    request_id: str,
    *,
    database_path: Path | None = None,
) -> list[dict[str, Any]]:
    with db(database_path) as connection:
        rows = connection.execute(
            """
            SELECT c.*, d.file_name, d.quality_score,
                   d.is_official_course_content,
                   e.relevance_score AS rerank_score,
                   e.answer_evidence_id
            FROM retrieved_evidence e
            JOIN document_chunks c ON c.chunk_id = e.chunk_id
            JOIN course_documents d ON d.document_id = c.document_id
            WHERE e.request_id = ? AND e.source_type = 'local_pdf'
              AND e.selected_for_answer = 1
            ORDER BY e.relevance_score DESC
            """,
            (request_id,),
        ).fetchall()
    result = []
    for index, row in enumerate(rows, 1):
        item = dict(row)
        item["source_type"] = "local_pdf"
        item["evidence_id"] = item.get("answer_evidence_id") or f"E{index}"
        item["source_authority"] = (
            1.0 if item["is_official_course_content"] else 0.7
        )
        result.append(item)
    return result


def handle_consent(
    decision: ConsentDecision,
    user_id: str,
    *,
    database_path: Path | None = None,
) -> dict[str, Any]:
    with db(database_path) as connection:
        request_row = connection.execute(
            "SELECT * FROM tutor_requests WHERE request_id = ? AND user_id = ?",
            (decision.request_id, user_id),
        ).fetchone()
    if request_row is None:
        return {
            "request_id": decision.request_id,
            "status": "not_found",
            "scope_status": "CONSENT_INVALID",
            "message": "Không tìm thấy yêu cầu tương ứng với consent.",
        }
    request = dict(request_row)
    if request["scope_status"] not in CONSENT_ELIGIBLE:
        return {
            "request_id": decision.request_id,
            "status": "consent_rejected",
            "scope_status": "CONSENT_INVALID",
            "message": "Yêu cầu này không đủ điều kiện chạy Web Search.",
        }
    if request["course_id"] not in settings.allowed_courses:
        return {
            "request_id": decision.request_id,
            "status": "forbidden",
            "scope_status": "PERMISSION_DENIED",
            "message": "Bạn không còn quyền truy cập khóa học này.",
        }
    with db(database_path) as connection:
        terminal_run = connection.execute(
            """
            SELECT r.status, r.result_json
            FROM web_search_runs r
            JOIN web_consents c ON c.consent_id = r.consent_id
            WHERE r.request_id = ? AND c.user_id = ?
              AND r.status IN ('SUCCEEDED', 'FAILED')
            """,
            (decision.request_id, user_id),
        ).fetchone()
    if terminal_run and terminal_run["result_json"]:
        return json.loads(terminal_run["result_json"])

    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.consent_ttl_minutes)
    consent_id = f"cons_{uuid.uuid4().hex[:18]}"
    run_id = f"web_{uuid.uuid4().hex[:18]}"
    request_created_at = datetime.fromisoformat(request["created_at"])
    if now > request_created_at + timedelta(minutes=settings.consent_ttl_minutes):
        return {
            "request_id": decision.request_id,
            "status": "consent_rejected",
            "scope_status": "CONSENT_EXPIRED",
            "message": "Yêu cầu consent đã hết hạn; hãy gửi lại câu hỏi.",
        }
    missing = json.loads(request["missing_information"] or "[]")
    web_context = _web_missing_context(missing)
    current_plan = build_web_search_plan(request["question"], web_context)
    if request.get("web_search_plan_json"):
        try:
            plan = json.loads(request["web_search_plan_json"])
        except (TypeError, json.JSONDecodeError):
            return {
                "request_id": decision.request_id,
                "status": "consent_rejected",
                "scope_status": "CONSENT_PLAN_INVALID",
                "message": "Kế hoạch Web Search đã lưu không hợp lệ; hãy gửi lại câu hỏi.",
            }
        if (
            plan.get("query_hash") != request.get("web_search_plan_hash")
            or current_plan["query_hash"] != request.get("web_search_plan_hash")
        ):
            return {
                "request_id": decision.request_id,
                "status": "consent_rejected",
                "scope_status": "CONSENT_PLAN_CHANGED",
                "message": (
                    "Cấu hình hoặc truy vấn Web Search đã thay đổi từ lúc xin phép; "
                    "hãy gửi lại câu hỏi để xem kế hoạch mới."
                ),
            }
    else:
        plan = current_plan
    existing_run_status: str | None = None
    with db(database_path) as connection:
        existing_consent = connection.execute(
            """
            SELECT c.consent_id, c.status AS consent_status, c.expires_at,
                   r.run_id, r.status AS run_status, r.result_json
            FROM web_consents c
            LEFT JOIN web_search_runs r ON r.consent_id = c.consent_id
            WHERE c.request_id = ? AND c.user_id = ?
            """,
            (decision.request_id, user_id),
        ).fetchone()
        if existing_consent:
            cached = existing_consent["result_json"]
            if cached and existing_consent["run_status"] in {"SUCCEEDED", "FAILED"}:
                return json.loads(cached)
            if (
                existing_consent["consent_status"] == "granted"
                and existing_consent["run_status"] == "AUTHORIZED"
                and existing_consent["expires_at"] > now.isoformat()
            ):
                consent_id = existing_consent["consent_id"]
                run_id = existing_consent["run_id"]
                existing_run_status = "AUTHORIZED"
            else:
                return {
                    "request_id": decision.request_id,
                    "status": "consent_rejected",
                    "scope_status": (
                        "WEB_SEARCH_IN_PROGRESS"
                        if existing_consent["run_status"] == "RUNNING"
                        else "CONSENT_ALREADY_RECORDED"
                    ),
                    "message": "Quyết định consent cho câu hỏi này đã được ghi nhận.",
                }
        if request["answer_mode"] != "local_limited":
            return {
                "request_id": decision.request_id,
                "status": "consent_rejected",
                "scope_status": "CONSENT_INVALID",
                "message": "Yêu cầu này đã được trả lời từ kho tri thức hiện có.",
            }
        if existing_run_status is None:
            if decision.decision == "granted":
                cutoff = (now - timedelta(hours=1)).isoformat()
                recent_runs = connection.execute(
                    """
                    SELECT COUNT(*) FROM web_search_runs
                    WHERE user_id = ? AND started_at >= ?
                    """,
                    (user_id, cutoff),
                ).fetchone()[0]
                if recent_runs >= getattr(
                    settings, "web_search_max_runs_per_hour", 10
                ):
                    return {
                        "request_id": decision.request_id,
                        "status": "consent_rejected",
                        "scope_status": "WEB_SEARCH_QUOTA_EXCEEDED",
                        "message": (
                            "Bạn đã đạt giới hạn lượt Web Search trong một giờ; "
                            "vui lòng thử lại sau."
                        ),
                    }
            try:
                connection.execute(
                    """
                    INSERT INTO web_consents(
                        consent_id, request_id, user_id, status, scope, query_hash,
                        search_query_hash, plan_version, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, 'single_query', ?, ?, ?, ?, ?)
                    """,
                    (
                        consent_id,
                        decision.request_id,
                        user_id,
                        decision.decision,
                        _query_hash(request["question"]),
                        plan["query_hash"],
                        plan["version"],
                        now.isoformat(),
                        expires.isoformat(),
                    ),
                )
                if decision.decision == "granted":
                    connection.execute(
                        """
                        INSERT INTO web_search_runs(
                            run_id, request_id, consent_id, user_id, query_hash,
                            status, provider, engine, model, redaction_count,
                            started_at
                        ) VALUES (?, ?, ?, ?, ?, 'AUTHORIZED', ?, ?, ?, ?, ?)
                        """,
                        (
                            run_id,
                            decision.request_id,
                            consent_id,
                            user_id,
                            plan["query_hash"],
                            plan["provider"],
                            plan["engine"],
                            plan["model"],
                            plan["redaction_count"],
                            now.isoformat(),
                        ),
                    )
                    connection.execute(
                        """
                        UPDATE web_consents SET search_run_id = ?
                        WHERE consent_id = ?
                        """,
                        (run_id, consent_id),
                    )
            except sqlite3.IntegrityError:
                return {
                    "request_id": decision.request_id,
                    "status": "consent_rejected",
                    "scope_status": "CONSENT_ALREADY_RECORDED",
                    "message": "Quyết định consent cho câu hỏi này đã được ghi nhận.",
                }
    audit(
        "web_consent",
        "consent",
        decision.decision,
        {
            "scope": "single_query",
            "expires_at": expires.isoformat(),
            "query_hash": plan["query_hash"],
            "plan_version": plan["version"],
        },
        request_id=decision.request_id,
        path=database_path,
    )

    local_answer = request["local_answer"] or (
        "Theo tài liệu khóa học: chưa có đủ bằng chứng để trả lời."
    )
    evidence = _load_request_evidence(
        decision.request_id, database_path=database_path
    )
    local_citations = _validate_local_citations(
        citation_records(evidence), database_path=database_path
    )

    if decision.decision == "denied":
        return {
            "request_id": decision.request_id,
            "status": "answered",
            "scope_status": request["scope_status"],
            "answer_mode": "local_limited",
            "answer": local_answer,
            "citations": local_citations,
            "ai_mode": request["model_version"],
            "trace": [_trace("consent", "denied"), _trace("web_search", "not_called")],
        }

    # Atomic authorization/consumption gate. Only one concurrent caller can move an
    # authorized run to RUNNING.
    with db(database_path) as connection:
        valid_consent = connection.execute(
            """
            SELECT 1 FROM web_consents
            WHERE consent_id = ? AND request_id = ? AND user_id = ?
              AND status = 'granted' AND query_hash = ? AND expires_at > ?
              AND search_query_hash = ? AND plan_version = ?
            """,
            (
                consent_id,
                decision.request_id,
                user_id,
                _query_hash(request["question"]),
                datetime.now(timezone.utc).isoformat(),
                plan["query_hash"],
                plan["version"],
            ),
        ).fetchone()
        claimed = 0
        if valid_consent:
            cursor = connection.execute(
                """
                UPDATE web_search_runs SET status = 'RUNNING', started_at = ?
                WHERE run_id = ? AND request_id = ? AND status = 'AUTHORIZED'
                """,
                (datetime.now(timezone.utc).isoformat(), run_id, decision.request_id),
            )
            claimed = cursor.rowcount
            if claimed:
                connection.execute(
                    """
                    UPDATE web_consents SET consumed_at = ?
                    WHERE consent_id = ? AND consumed_at IS NULL
                    """,
                    (datetime.now(timezone.utc).isoformat(), consent_id),
                )
    if not valid_consent:
        return {
            "request_id": decision.request_id,
            "status": "consent_rejected",
            "scope_status": "CONSENT_INVALID",
            "message": "Consent không hợp lệ hoặc đã hết hạn.",
        }
    if not claimed:
        return {
            "request_id": decision.request_id,
            "status": "consent_rejected",
            "scope_status": "WEB_SEARCH_IN_PROGRESS",
            "message": "Lượt Web Search này đã được tiến trình khác nhận xử lý.",
        }

    started = perf_counter()
    metadata: dict[str, Any] = {}
    try:
        web_result = generate_web_answer(
            request["question"],
            web_context,
            evidence,
            search_plan=plan,
        )
        answer, web_citations, ai_mode = web_result
        metadata = dict(getattr(web_result, "metadata", {}))
        if metadata.get("query_hash") not in {None, plan["query_hash"]}:
            raise OpenRouterError(
                "WEB_QUERY_PLAN_MISMATCH",
                "Truy vấn thực thi không khớp với kế hoạch đã consent.",
                metadata=dict(metadata),
            )
        local_section = (
            local_answer
            if local_answer.lstrip().startswith("## Theo tài liệu VLearn")
            else f"## Theo tài liệu VLearn\n\n{local_answer}"
        )
        separated_answer = (
            f"{local_section}\n\n"
            "## Thông tin tham khảo bên ngoài\n\n"
            f"{answer}\n\n"
            "## Nguyên tắc đối chiếu\n\n"
            "Nguồn web là thông tin tham khảo được trình bày riêng và không ghi đè "
            "nội dung chính thức của khóa học. Khi làm bài theo khóa học, hãy ưu tiên "
            "tài liệu và hướng dẫn của giảng viên."
        )
        valid_web = validate_web_citations(web_citations)
        if not valid_web:
            metadata["citation_count"] = 0
            raise OpenRouterError(
                "WEB_NO_TRUSTED_SOURCES",
                "Live Web Search không trả về citation đạt source policy.",
                metadata=dict(metadata),
            )
        accessed_at = datetime.now(timezone.utc).isoformat()
        for citation in valid_web:
            citation["accessed_at"] = accessed_at
        response_web = [
            {
                key: citation.get(key)
                for key in (
                    "source_type",
                    "evidence_id",
                    "url",
                    "title",
                    "published_at",
                    "authority_score",
                    "relationship",
                    "accessed_at",
                    "content_provider",
                    "fetch_status",
                )
                if citation.get(key) is not None
            }
            for citation in valid_web
        ]
        answer_mode = "local_plus_web" if local_citations else "web_only"
        response_payload = {
            "request_id": decision.request_id,
            "status": "answered",
            "scope_status": request["scope_status"],
            "answer_mode": answer_mode,
            "answer": separated_answer,
            "citations": local_citations + response_web,
            "ai_mode": ai_mode,
            "trace": [
                _trace("consent", "granted"),
                _trace("web_query_plan", "validated", redactions=plan["redaction_count"]),
                _trace("web_search", "completed", sources=len(valid_web)),
                _trace("source_policy", "passed"),
                _trace("citation_validator", "passed"),
            ],
        }
        latency_ms = round((perf_counter() - started) * 1000)
        with db(database_path) as connection:
            connection.executemany(
                """
                INSERT INTO retrieved_evidence(
                    evidence_id, request_id, source_type, url, canonical_url,
                    domain, title, content_hash, published_at, accessed_at,
                    content_provider, fetch_status, relevance_score,
                    authority_score, relationship,
                    answer_evidence_id, selected_for_answer
                ) VALUES (
                    ?, ?, 'web', ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, 1
                )
                """,
                [
                    (
                        stable_id(
                            "ev_web",
                            f"{decision.request_id}:{citation['url']}",
                        ),
                        decision.request_id,
                        citation["url"],
                        citation["url"],
                        citation.get("domain"),
                        citation.get("title"),
                        citation.get("content_hash"),
                        citation.get("published_at"),
                        citation.get("accessed_at"),
                        citation.get("content_provider"),
                        citation.get("fetch_status"),
                        citation.get("authority_score", 0.68),
                        citation.get("relationship", "extends"),
                        citation.get("evidence_id"),
                    )
                    for citation in valid_web
                ],
            )
            _save_web_fetch_attempts(
                connection,
                run_id,
                decision.request_id,
                list(metadata.get("fetch_attempts") or []),
            )
            connection.execute(
                """
                UPDATE tutor_requests SET answer_mode = ?,
                    model_version = ?, prompt_version = ?
                WHERE request_id = ?
                """,
                (
                    answer_mode,
                    ai_mode,
                    f"{LOCAL_PROMPT_VERSION}+{WEB_PROMPT_VERSION}",
                    decision.request_id,
                ),
            )
            connection.execute(
                """
                UPDATE web_search_runs
                SET status = 'SUCCEEDED', tool_calls = ?, result_count = ?,
                    citation_count = ?, input_tokens = ?, output_tokens = ?,
                    redaction_count = ?, latency_ms = ?, result_json = ?,
                    fetch_provider = ?, fetch_count = ?,
                    fetch_success_count = ?, fetch_credits = ?,
                    fetch_cost_unknown_count = ?, completed_at = ?
                WHERE run_id = ? AND status = 'RUNNING'
                """,
                (
                    metadata.get("tool_calls", 1),
                    metadata.get("result_count", len(valid_web)),
                    len(valid_web),
                    metadata.get("input_tokens", 0),
                    metadata.get("output_tokens", 0),
                    metadata.get("redaction_count", plan["redaction_count"]),
                    latency_ms,
                    json.dumps(response_payload, ensure_ascii=False),
                    metadata.get("fetch_provider"),
                    metadata.get("fetch_count", 0),
                    metadata.get("fetch_success_count", 0),
                    metadata.get("fetch_credits", 0),
                    metadata.get("fetch_cost_unknown_count", 0),
                    accessed_at,
                    run_id,
                ),
            )
        audit(
            "web_search",
            "web_retrieval",
            "success",
            {
                "run_id": run_id,
                "citation_count": len(valid_web),
                "tool_calls": metadata.get("tool_calls", 1),
                "latency_ms": latency_ms,
                "query_hash": plan["query_hash"],
                "fetch_provider": metadata.get("fetch_provider"),
                "fetch_count": metadata.get("fetch_count", 0),
                "fetch_success_count": metadata.get(
                    "fetch_success_count", 0
                ),
                "fetch_credits": metadata.get("fetch_credits", 0),
                "fetch_cost_unknown_count": metadata.get(
                    "fetch_cost_unknown_count", 0
                ),
            },
            request_id=decision.request_id,
            path=database_path,
        )
        return response_payload
    except Exception as exc:
        latency_ms = round((perf_counter() - started) * 1000)
        failure_metadata = dict(metadata)
        if isinstance(exc, OpenRouterError):
            failure_metadata.update(exc.metadata)
        error_code = (
            exc.code if isinstance(exc, OpenRouterError) else "WEB_INTERNAL_ERROR"
        )
        client_message = (
            str(exc)
            if isinstance(exc, OpenRouterError)
            else "Live Web Search không thể hoàn tất; hệ thống giữ nguyên câu trả lời local."
        )
        failure_payload = {
            "request_id": decision.request_id,
            "status": "web_error",
            "scope_status": request["scope_status"],
            "answer_mode": "local_limited",
            "answer": local_answer,
            "message": client_message,
            "citations": local_citations,
            "ai_mode": request["model_version"],
            "trace": [
                _trace("consent", "granted"),
                _trace("web_search", "failed", error_code=error_code),
            ],
        }
        with db(database_path) as connection:
            _save_web_fetch_attempts(
                connection,
                run_id,
                decision.request_id,
                list(failure_metadata.get("fetch_attempts") or []),
            )
            connection.execute(
                """
                UPDATE web_search_runs
                SET status = 'FAILED', error_code = ?, tool_calls = ?,
                    result_count = ?, citation_count = ?, input_tokens = ?,
                    output_tokens = ?, redaction_count = ?, latency_ms = ?,
                    result_json = ?, fetch_provider = ?, fetch_count = ?,
                    fetch_success_count = ?, fetch_credits = ?,
                    fetch_cost_unknown_count = ?, completed_at = ?
                WHERE run_id = ? AND status = 'RUNNING'
                """,
                (
                    error_code,
                    failure_metadata.get("tool_calls", 0),
                    failure_metadata.get("result_count", 0),
                    failure_metadata.get("citation_count", 0),
                    failure_metadata.get("input_tokens", 0),
                    failure_metadata.get("output_tokens", 0),
                    failure_metadata.get(
                        "redaction_count", plan["redaction_count"]
                    ),
                    latency_ms,
                    json.dumps(failure_payload, ensure_ascii=False),
                    failure_metadata.get("fetch_provider"),
                    failure_metadata.get("fetch_count", 0),
                    failure_metadata.get("fetch_success_count", 0),
                    failure_metadata.get("fetch_credits", 0),
                    failure_metadata.get(
                        "fetch_cost_unknown_count", 0
                    ),
                    datetime.now(timezone.utc).isoformat(),
                    run_id,
                ),
            )
        audit(
            "web_search",
            "web_retrieval",
            "failed",
            {
                "run_id": run_id,
                "error_code": error_code,
                "error_type": type(exc).__name__,
                "latency_ms": latency_ms,
                "tool_calls": failure_metadata.get("tool_calls", 0),
                "result_count": failure_metadata.get("result_count", 0),
                "citation_count": failure_metadata.get(
                    "citation_count", 0
                ),
                "input_tokens": failure_metadata.get("input_tokens", 0),
                "output_tokens": failure_metadata.get(
                    "output_tokens", 0
                ),
                "redaction_count": failure_metadata.get(
                    "redaction_count", plan["redaction_count"]
                ),
                "fetch_provider": failure_metadata.get("fetch_provider"),
                "fetch_count": failure_metadata.get("fetch_count", 0),
                "fetch_credits": failure_metadata.get("fetch_credits", 0),
                "fetch_cost_unknown_count": failure_metadata.get(
                    "fetch_cost_unknown_count", 0
                ),
            },
            request_id=decision.request_id,
            path=database_path,
        )
        return failure_payload
