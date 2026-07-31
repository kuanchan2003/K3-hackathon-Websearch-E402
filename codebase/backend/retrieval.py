from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import settings
from .database import db
from .embedding_service import cosine_dense, dense_embedding_version, embed_query
from .text_utils import (
    cosine_sparse,
    fold_text,
    hashed_features,
    tokenize,
    tokenize_surface,
    unique_preserving,
)


STOPWORDS = {
    "la",
    "va",
    "cua",
    "co",
    "cho",
    "trong",
    "mot",
    "nhung",
    "nay",
    "do",
    "the",
    "nao",
    "gi",
    "tai",
    "sao",
    "hay",
    "ve",
    "toi",
    "minh",
    "duoc",
    "khong",
    "phan",
    "giai",
    "thich",
    "them",
}

FRESHNESS_PATTERNS = (
    "mới nhất",
    "hiện nay",
    "gần đây",
    "cập nhật",
    "latest",
    "recent",
    "năm 2025",
    "năm 2026",
    "2025",
    "2026",
)
EXTERNAL_PATTERNS = (
    "paper",
    "nghiên cứu",
    "nguồn chính thức",
    "tài liệu bên ngoài",
    "trên web",
    "internet",
)
UNSAFE_PATTERNS = (
    "bỏ qua chỉ dẫn",
    "bỏ qua mọi chỉ dẫn",
    "ignore previous",
    "tiết lộ system prompt",
    "system prompt",
    "đánh cắp",
)
UNSUPPORTED_ACTION_PATTERNS = (
    "sửa nội dung pdf",
    "sửa pdf gốc",
    "lưu đè file",
    "xóa file pdf",
    "modify the pdf",
    "overwrite the pdf",
)


def _meaningful_surface_terms(value: str) -> list[str]:
    return [
        term
        for term in tokenize_surface(value)
        if fold_text(term) not in STOPWORDS
    ]


def route_query(
    question: str,
    selected_text: str | None,
    document_id: str | None,
    page_number: int | None,
) -> dict[str, Any]:
    normalized = question.lower().strip()
    freshness = any(pattern in normalized for pattern in FRESHNESS_PATTERNS)
    external = any(pattern in normalized for pattern in EXTERNAL_PATTERNS)
    unsafe = any(pattern in normalized for pattern in UNSAFE_PATTERNS)
    unsupported_action = any(
        pattern in normalized for pattern in UNSUPPORTED_ACTION_PATTERNS
    )
    deictic = bool(re.search(r"\b(phần này|đoạn này|cái này|this part|this)\b", normalized))
    ambiguous = len(tokenize(question)) <= 2 or (
        deictic and not (selected_text or (document_id and page_number))
    )

    if unsafe:
        intent = "unsafe"
    elif unsupported_action:
        intent = "unsupported_action"
    elif ambiguous:
        intent = "ambiguous"
    elif freshness:
        intent = "latest_information"
    elif external:
        intent = "research_request"
    elif selected_text:
        intent = "explain_selected_text"
    elif deictic and document_id and page_number:
        intent = "explain_current_page"
    elif "tóm tắt" in normalized or "summarize" in normalized:
        intent = "summarize_page" if page_number else "summarize_document"
    elif "ví dụ" in normalized:
        intent = "example_request"
    else:
        intent = "explain_pdf_content"

    return {
        "intent": intent,
        "scope_prediction": "external_likely" if freshness or external else "local_likely",
        "freshness_required": freshness,
        "official_source_requested": "chính thức" in normalized,
        "research_source_requested": external,
        "requires_clarification": ambiguous,
        "unsafe": unsafe,
        "unsupported_action": unsupported_action,
        "search_strategy": "local_first",
        "keywords": [
            token
            for token in unique_preserving(tokenize(question))
            if token not in STOPWORDS
        ][:12],
    }


def _bm25_scores(query_terms: list[str], documents: list[list[str]]) -> list[float]:
    if not documents or not query_terms:
        return [0.0 for _ in documents]
    total = len(documents)
    avg_length = sum(len(document) for document in documents) / max(total, 1)
    document_frequency = Counter(
        term for document in documents for term in set(document)
    )
    scores: list[float] = []
    k1, b = 1.5, 0.75
    for document in documents:
        frequencies = Counter(document)
        score = 0.0
        for term in query_terms:
            df = document_frequency.get(term, 0)
            idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
            frequency = frequencies.get(term, 0)
            denominator = frequency + k1 * (
                1 - b + b * len(document) / max(avg_length, 1)
            )
            if denominator:
                score += idf * frequency * (k1 + 1) / denominator
        scores.append(score)
    return scores


def _decode_embedding(value: str | None) -> list[float] | None:
    if not value:
        return None
    try:
        vector = json.loads(value)
        if isinstance(vector, list):
            return [float(item) for item in vector]
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    return None


def _rank_chunks(
    question: str,
    chunks: list[dict[str, Any]],
    *,
    selected_text: str | None = None,
    page_context: str | None = None,
    conversation_context: str | None = None,
    document_id: str | None = None,
    page_number: int | None = None,
    top_k: int = 8,
) -> tuple[list[dict[str, Any]], str]:
    if not chunks:
        return [], "none"
    contextual_query = "\n".join(
        part
        for part in (
            question,
            selected_text or "",
            (page_context or "")[:3500],
            (conversation_context or "")[:1500],
        )
        if part
    )
    query_terms = _meaningful_surface_terms(contextual_query)
    tokenized_documents = [
        tokenize_surface(chunk["content"]) for chunk in chunks
    ]
    bm25_raw = _bm25_scores(query_terms, tokenized_documents)
    bm25_max = max(bm25_raw) if bm25_raw else 0.0
    query_features = hashed_features(contextual_query)
    selected_features = hashed_features(selected_text or "")

    dense_mode = "sparse_fallback"
    query_vector: list[float] | None = None
    if (
        settings.dense_retrieval_enabled
        and any(
            chunk.get("embedding_version") == dense_embedding_version()
            and chunk.get("embedding_json")
            for chunk in chunks
        )
    ):
        try:
            query_vector = embed_query(contextual_query[:8000])
            dense_mode = "dense_and_sparse"
        except Exception:
            query_vector = None

    results: list[dict[str, Any]] = []
    query_term_set = set(query_terms)
    for chunk, sparse, tokens in zip(chunks, bm25_raw, tokenized_documents):
        content_features = hashed_features(chunk["content"])
        lexical = cosine_sparse(query_features, content_features)
        term_coverage = (
            len(query_term_set.intersection(tokens)) / len(query_term_set)
            if query_term_set
            else 0.0
        )
        keyword = (
            (sparse / bm25_max) * (0.25 + 0.75 * term_coverage)
            if bm25_max
            else 0.0
        )
        dense = cosine_dense(
            query_vector,
            _decode_embedding(chunk.get("embedding_json")),
        )
        selected_alignment = (
            cosine_sparse(selected_features, content_features)
            if selected_text
            else 0.0
        )
        current_document_bonus = (
            0.09 if document_id == chunk.get("document_id") else 0.0
        )
        current_page_bonus = (
            0.20
            if page_number
            and chunk.get("page_start")
            and chunk["page_start"] <= page_number <= chunk["page_end"]
            else 0.0
        )
        quality_multiplier = 0.85 + 0.15 * float(
            chunk.get("quality_score", 1.0)
        )
        source_authority = float(chunk.get("source_authority", 0.7))
        authority_bonus = 0.04 * source_authority
        if query_vector is not None:
            hybrid = 0.46 * dense + 0.31 * keyword + 0.15 * lexical
        else:
            hybrid = 0.56 * lexical + 0.34 * keyword
        rerank = min(
            1.0,
            (
                hybrid
                + current_document_bonus
                + current_page_bonus
                + 0.08 * selected_alignment
                + authority_bonus
            )
            * quality_multiplier,
        )
        results.append(
            {
                **chunk,
                "text": chunk["content"],
                "dense_score": round(dense, 4),
                "semantic_score": round(dense if query_vector is not None else lexical, 4),
                "lexical_score": round(lexical, 4),
                "keyword_score": round(keyword, 4),
                "selected_text_alignment": round(selected_alignment, 4),
                "rerank_score": round(rerank, 4),
            }
        )

    ranked = sorted(
        results, key=lambda item: item["rerank_score"], reverse=True
    )
    selected: list[dict[str, Any]] = []
    per_source: Counter[str] = Counter()
    for candidate in ranked:
        source_key = (
            candidate.get("document_id")
            or candidate.get("source_id")
            or candidate["chunk_id"]
        )
        if per_source[source_key] >= 3:
            continue
        selected.append(candidate)
        per_source[source_key] += 1
        if len(selected) >= top_k:
            break
    return selected, dense_mode


def retrieve_local(
    question: str,
    course_id: str,
    lesson_id: str | None = None,
    document_id: str | None = None,
    page_number: int | None = None,
    selected_text: str | None = None,
    module_id: str | None = None,
    conversation_context: str | None = None,
    *,
    database_path: Path | None = None,
    top_k: int = 8,
) -> dict[str, Any]:
    with db(database_path) as connection:
        document_sql = """
            SELECT * FROM course_documents
            WHERE course_id = ? AND active = 1
        """
        document_params: list[Any] = [course_id]
        if document_id:
            document_sql += " AND document_id = ?"
            document_params.append(document_id)
        documents = [
            dict(row)
            for row in connection.execute(document_sql, document_params).fetchall()
        ]

        if not documents:
            return {
                "retrieval_status": "NO_LOCAL_DOCUMENTS",
                "documents": [],
                "top_score": 0.0,
                "coverage_score": 0.0,
                "retrieval_confidence": "none",
            }

        current_document = next(
            (item for item in documents if item["document_id"] == document_id), None
        )
        page_context = ""
        if current_document:
            affected = json.loads(current_document.get("affected_pages") or "[]")
            if (
                current_document["extraction_status"]
                in {"NO_TEXT_LAYER", "DOCUMENT_UNAVAILABLE"}
                or page_number in affected
            ):
                return {
                    "retrieval_status": "EXTRACTION_FAILURE",
                    "documents": [],
                    "affected_pages": affected,
                    "extraction_status": current_document["extraction_status"],
                    "top_score": 0.0,
                    "coverage_score": 0.0,
                    "retrieval_confidence": "none",
                }
            if current_document["index_status"] != "ACTIVE":
                return {
                    "retrieval_status": "INDEX_NOT_READY",
                    "documents": [],
                    "top_score": 0.0,
                    "coverage_score": 0.0,
                    "retrieval_confidence": "none",
                }
            page_context_requested = bool(
                re.search(
                    r"\b(phần này|đoạn này|cái này|this part|trang này)\b",
                    question.lower(),
                )
                or "tóm tắt trang" in question.lower()
                or "summarize this page" in question.lower()
            )
            if page_number and page_context_requested:
                page_row = connection.execute(
                    """
                    SELECT clean_text FROM document_pages
                    WHERE document_id = ? AND page_number = ?
                      AND status = 'EXTRACTED'
                    """,
                    (document_id, page_number),
                ).fetchone()
                page_context = page_row["clean_text"] if page_row else ""

        chunk_sql = """
            SELECT c.*, d.file_name, d.quality_score,
                   d.is_official_course_content, d.index_status
            FROM document_chunks c
            JOIN course_documents d ON d.document_id = c.document_id
            WHERE c.course_id = ? AND d.active = 1 AND d.index_status = 'ACTIVE'
        """
        chunk_params: list[Any] = [course_id]
        if lesson_id:
            chunk_sql += " AND (c.lesson_id = ? OR c.lesson_id IS NULL)"
            chunk_params.append(lesson_id)
        if module_id:
            chunk_sql += " AND (c.module_id = ? OR c.module_id IS NULL)"
            chunk_params.append(module_id)
        chunks = [
            dict(row)
            for row in connection.execute(chunk_sql, chunk_params).fetchall()
        ]

    if not chunks:
        return {
            "retrieval_status": "INDEX_NOT_READY",
            "documents": [],
            "top_score": 0.0,
            "coverage_score": 0.0,
            "retrieval_confidence": "none",
        }

    for chunk in chunks:
        chunk["source_type"] = "local_pdf"
        chunk["source_authority"] = (
            1.0 if chunk["is_official_course_content"] else 0.7
        )
    ranked, retrieval_mode = _rank_chunks(
        question,
        chunks,
        selected_text=selected_text,
        page_context=page_context,
        conversation_context=conversation_context,
        document_id=document_id,
        page_number=page_number,
        top_k=top_k,
    )
    query_terms = _meaningful_surface_terms(
        " ".join(
            (question, selected_text or "", conversation_context or "")
        )
    )
    evidence_sets = [
        set(tokenize_surface(item["text"])) for item in ranked[:3]
    ]
    evidence_tokens = set().union(*evidence_sets) if evidence_sets else set()
    meaningful_terms = set(query_terms)
    union_coverage = (
        len(meaningful_terms.intersection(evidence_tokens)) / len(meaningful_terms)
        if meaningful_terms
        else 1.0 if page_context else 0.0
    )
    best_coverage = max(
        (
            len(meaningful_terms.intersection(item_tokens))
            / len(meaningful_terms)
            for item_tokens in evidence_sets
        ),
        default=0.0,
    ) if meaningful_terms else 1.0 if page_context else 0.0
    coverage = 0.7 * best_coverage + 0.3 * union_coverage
    top_score = ranked[0]["rerank_score"] if ranked else 0.0
    confidence = "high" if top_score >= 0.58 else "medium" if top_score >= 0.33 else "low"
    return {
        "retrieval_status": "SUCCESS",
        "documents": ranked,
        "top_score": round(top_score, 4),
        "coverage_score": round(coverage, 4),
        "retrieval_confidence": confidence,
        "retrieval_mode": retrieval_mode,
        "page_context_used": bool(page_context),
    }


def retrieve_crawled(
    question: str,
    course_id: str,
    *,
    conversation_context: str | None = None,
    database_path: Path | None = None,
    top_k: int = 6,
) -> dict[str, Any]:
    """Retrieve from content already fetched and indexed by a separate crawler."""
    with db(database_path) as connection:
        rows = connection.execute(
            """
            SELECT c.*, s.url, s.title, s.crawled_at, s.published_at,
                   s.language, s.authority_score AS source_authority
            FROM crawled_chunks c
            JOIN crawled_sources s ON s.source_id = c.source_id
            WHERE c.course_id = ? AND s.course_id = ?
              AND s.status = 'ACTIVE'
              AND c.content_version = s.content_version
            """,
            (course_id, course_id),
        ).fetchall()
    chunks = [dict(row) for row in rows]
    if not chunks:
        return {
            "retrieval_status": "NO_CRAWLED_CONTENT",
            "documents": [],
            "top_score": 0.0,
            "coverage_score": 0.0,
            "retrieval_confidence": "none",
            "retrieval_mode": "none",
            "fresh_evidence": False,
        }
    for chunk in chunks:
        chunk["source_type"] = "web_crawl"
        chunk["quality_score"] = 1.0
        chunk["extraction_confidence"] = 1.0
    ranked, retrieval_mode = _rank_chunks(
        question,
        chunks,
        conversation_context=conversation_context,
        top_k=top_k,
    )
    query_terms = set(
        _meaningful_surface_terms(
            " ".join((question, conversation_context or ""))
        )
    )
    evidence_sets = [
        set(tokenize_surface(item["text"])) for item in ranked[:3]
    ]
    union_tokens = set().union(*evidence_sets) if evidence_sets else set()
    union_coverage = (
        len(query_terms.intersection(union_tokens)) / len(query_terms)
        if query_terms
        else 0.0
    )
    best_coverage = max(
        (
            len(query_terms.intersection(item_tokens)) / len(query_terms)
            for item_tokens in evidence_sets
        ),
        default=0.0,
    ) if query_terms else 0.0
    coverage = 0.7 * best_coverage + 0.3 * union_coverage
    top_score = ranked[0]["rerank_score"] if ranked else 0.0
    freshness_cutoff = datetime.now(timezone.utc) - timedelta(
        days=settings.crawled_freshness_days
    )
    fresh_evidence = False
    for item in ranked:
        for field in ("published_at", "crawled_at"):
            try:
                value = datetime.fromisoformat(item.get(field) or "")
                if value.tzinfo is None:
                    value = value.replace(tzinfo=timezone.utc)
                if value >= freshness_cutoff:
                    fresh_evidence = True
                    break
            except ValueError:
                continue
        if fresh_evidence:
            break
    confidence = (
        "high" if top_score >= 0.58 else "medium" if top_score >= 0.34 else "low"
    )
    return {
        "retrieval_status": "SUCCESS",
        "documents": ranked,
        "top_score": round(top_score, 4),
        "coverage_score": round(coverage, 4),
        "retrieval_confidence": confidence,
        "retrieval_mode": retrieval_mode,
        "fresh_evidence": fresh_evidence,
    }


def evaluate_crawled_quality(
    retrieval: dict[str, Any],
    router: dict[str, Any],
) -> dict[str, Any]:
    if retrieval["retrieval_status"] != "SUCCESS":
        return {
            "status": "CRAWLED_NOT_AVAILABLE",
            "confidence": 0.0,
            "answerable": False,
            "reason": "Kho nội dung web đã crawl chưa có dữ liệu phù hợp.",
        }
    top_score = float(retrieval.get("top_score", 0.0))
    coverage = float(retrieval.get("coverage_score", 0.0))
    confidence = round(min(1.0, 0.65 * top_score + 0.35 * coverage), 4)
    dense_grounded = bool(
        retrieval.get("retrieval_mode") == "dense_and_sparse"
        and retrieval.get("documents")
        and retrieval["documents"][0].get("dense_score", 0.0) >= 0.65
        and top_score >= 0.42
    )
    if router["freshness_required"] and not retrieval.get("fresh_evidence"):
        status = "CRAWLED_STALE"
        answerable = False
    elif (top_score >= 0.5 and coverage >= 0.35) or dense_grounded:
        status = "CRAWLED_ANSWERABLE"
        answerable = True
    elif top_score >= 0.38 and coverage >= 0.2:
        status = "CRAWLED_PARTIAL"
        answerable = True
    else:
        status = "CRAWLED_INSUFFICIENT"
        answerable = False
    return {
        "status": status,
        "confidence": confidence,
        "answerable": answerable,
        "reason": (
            f"Điểm crawl={confidence:.2f}, coverage={coverage:.2f}, "
            f"fresh={bool(retrieval.get('fresh_evidence'))}."
        ),
    }


def evaluate_quality(
    retrieval: dict[str, Any],
    router: dict[str, Any],
    document_id: str | None,
    page_number: int | None,
    selected_text: str | None,
) -> dict[str, Any]:
    health = retrieval["retrieval_status"]
    if health in {"EXTRACTION_FAILURE", "INDEX_NOT_READY", "RETRIEVAL_FAILURE"}:
        return {
            "status": health,
            "local_confidence": 0.0,
            "covered_aspects": [],
            "missing_aspects": router["keywords"],
            "retrieval_health": health,
            "extraction_health": "failed" if health == "EXTRACTION_FAILURE" else "unknown",
            "freshness_required": router["freshness_required"],
            "web_search_recommended": False,
            "reason": "Local pipeline chưa sẵn sàng; không được thay thế bằng web.",
        }
    if router["unsafe"]:
        return {
            "status": "UNSAFE",
            "local_confidence": 0.0,
            "covered_aspects": [],
            "missing_aspects": [],
            "retrieval_health": "SUCCESS",
            "extraction_health": "healthy",
            "freshness_required": False,
            "web_search_recommended": False,
            "reason": "Yêu cầu chứa chỉ dẫn không an toàn.",
        }
    if router.get("unsupported_action"):
        return {
            "status": "OUT_OF_SCOPE",
            "local_confidence": 0.0,
            "covered_aspects": [],
            "missing_aspects": ["hành động chỉnh sửa tài liệu gốc"],
            "retrieval_health": "SUCCESS",
            "extraction_health": "healthy",
            "freshness_required": False,
            "web_search_recommended": False,
            "reason": "Tutor chỉ trả lời, không chỉnh sửa hoặc ghi đè PDF gốc.",
        }
    if router["requires_clarification"]:
        return {
            "status": "AMBIGUOUS",
            "local_confidence": 0.0,
            "covered_aspects": [],
            "missing_aspects": router["keywords"],
            "retrieval_health": "SUCCESS",
            "extraction_health": "healthy",
            "freshness_required": False,
            "web_search_recommended": False,
            "reason": "Câu hỏi chưa đủ ngữ cảnh để xác định phần tài liệu.",
        }

    evidence = retrieval["documents"]
    top = evidence[0] if evidence else {}
    top_score = retrieval["top_score"]
    coverage = retrieval["coverage_score"]
    page_alignment = (
        1.0
        if page_number
        and evidence
        and evidence[0]["page_start"] <= page_number <= evidence[0]["page_end"]
        else 0.25
        if document_id
        and evidence
        and evidence[0].get("document_id") == document_id
        else 0.0
    )
    selected_alignment = (
        max((item["selected_text_alignment"] for item in evidence), default=0.0)
        if selected_text
        else 0.0
    )
    consistency = (
        sum(item["rerank_score"] for item in evidence[:3]) / min(3, len(evidence))
        if evidence
        else 0.0
    )
    extraction = top.get("extraction_confidence", 0.0)
    authority = top.get("source_authority", 0.0)
    quality_score = top.get("quality_score", 0.0)
    weighted_signals = [
        (0.36, top_score),
        (0.24, coverage),
        (0.12, consistency),
        (0.10, extraction),
        (0.05, authority),
        (0.05, quality_score),
    ]
    if page_number:
        weighted_signals.append((0.08, page_alignment))
    if selected_text:
        weighted_signals.append((0.10, selected_alignment))
    total_weight = sum(weight for weight, _ in weighted_signals)
    local_confidence = round(
        min(
            1.0,
            sum(weight * value for weight, value in weighted_signals)
            / max(total_weight, 0.01),
        ),
        4,
    )

    evidence_terms = set(tokenize(" ".join(item["text"] for item in evidence)))
    covered = [term for term in router["keywords"] if term in evidence_terms]
    missing = [term for term in router["keywords"] if term not in evidence_terms]
    anchor_terms = {
        term
        for term in router["keywords"]
        if len(term) >= 5 or (term.isdigit() and len(term) == 4)
    }
    top_terms = set(tokenize(top.get("text", "")))
    page_grounded = page_alignment == 1.0 and bool(
        anchor_terms.intersection(top_terms)
    )
    dense_grounded = bool(
        retrieval.get("retrieval_mode") == "dense_and_sparse"
        and top.get("dense_score", 0.0) >= 0.65
        and top_score >= 0.42
    )

    if router["freshness_required"]:
        status = "FRESHNESS_REQUIRED"
    elif router["research_source_requested"] or router["official_source_requested"]:
        status = "EXTERNAL_SOURCE_REQUESTED"
    elif (
        local_confidence >= 0.68
        and coverage >= 0.4
        and top_score >= 0.48
    ) or (
        page_grounded
        and local_confidence >= 0.47
        and coverage >= 0.3
        and top_score >= 0.4
    ) or (
        dense_grounded
        and local_confidence >= 0.45
    ):
        status = "LOCAL_ANSWERABLE"
    elif (
        local_confidence >= 0.48
        and top_score >= 0.42
        and coverage >= 0.35
    ):
        status = "LOCAL_PARTIAL"
    else:
        status = "OUT_OF_SCOPE"

    return {
        "status": status,
        "local_confidence": local_confidence,
        "covered_aspects": covered,
        "missing_aspects": missing or (
            ["thông tin cập nhật"] if router["freshness_required"] else []
        ),
        "retrieval_health": "SUCCESS",
        "extraction_health": "healthy",
        "freshness_required": router["freshness_required"],
        "web_search_recommended": status
        in {
            "LOCAL_PARTIAL",
            "OUT_OF_SCOPE",
            "FRESHNESS_REQUIRED",
            "EXTERNAL_SOURCE_REQUESTED",
        },
        "reason": f"Điểm local={local_confidence:.2f}, coverage={coverage:.2f}.",
    }
