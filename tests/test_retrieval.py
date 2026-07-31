import json
from types import SimpleNamespace

from codebase.backend import retrieval
from codebase.backend.database import db
from codebase.backend.retrieval import evaluate_quality, retrieve_local, route_query


def test_page_aware_local_answerable(seeded_db):
    router = route_query(
        "Self-attention tính trọng số giữa các token như thế nào?",
        None,
        "doc_ai",
        1,
    )
    result = retrieve_local(
        "Self-attention tính trọng số giữa các token như thế nào?",
        "course_ai_01",
        "lesson_attention",
        "doc_ai",
        1,
        database_path=seeded_db,
    )
    quality = evaluate_quality(result, router, "doc_ai", 1, None)
    assert result["retrieval_status"] == "SUCCESS"
    assert result["documents"][0]["document_id"] == "doc_ai"
    assert quality["status"] == "LOCAL_ANSWERABLE"


def test_cross_course_filter_has_no_leakage(seeded_db):
    result = retrieve_local(
        "Mật khẩu nội bộ tuyệt mật",
        "course_ai_01",
        database_path=seeded_db,
    )
    assert all(item["document_id"] != "doc_other" for item in result["documents"])


def test_freshness_requires_consent_after_local_retrieval(seeded_db):
    router = route_query(
        "Ứng dụng self-attention mới nhất năm 2026 là gì?", None, "doc_ai", 1
    )
    result = retrieve_local(
        "Ứng dụng self-attention mới nhất năm 2026 là gì?",
        "course_ai_01",
        document_id="doc_ai",
        page_number=1,
        database_path=seeded_db,
    )
    quality = evaluate_quality(result, router, "doc_ai", 1, None)
    assert result["retrieval_status"] == "SUCCESS"
    assert quality["status"] == "FRESHNESS_REQUIRED"
    assert quality["web_search_recommended"] is True


def test_ambiguous_without_context_requests_clarification(seeded_db):
    router = route_query("Phần này?", None, None, None)
    result = retrieve_local(
        "Phần này?", "course_ai_01", database_path=seeded_db
    )
    quality = evaluate_quality(result, router, None, None, None)
    assert quality["status"] == "AMBIGUOUS"


def test_deictic_question_uses_current_page_context(seeded_db):
    router = route_query("Giải thích phần này.", None, "doc_ai", 1)
    result = retrieve_local(
        "Giải thích phần này.",
        "course_ai_01",
        document_id="doc_ai",
        page_number=1,
        database_path=seeded_db,
    )
    quality = evaluate_quality(result, router, "doc_ai", 1, None)
    assert result["page_context_used"] is True
    assert result["documents"][0]["page_start"] == 1
    assert quality["status"] == "LOCAL_ANSWERABLE"


def test_dense_retrieval_is_used_when_matching_vectors_exist(
    seeded_db, monkeypatch
):
    with db(seeded_db) as connection:
        connection.execute(
            """
            UPDATE document_chunks
            SET embedding_version = 'dense-test', embedding_json = ?
            WHERE chunk_id = 'chunk_ai'
            """,
            (json.dumps([1.0, 0.0]),),
        )
    monkeypatch.setattr(
        retrieval,
        "settings",
        SimpleNamespace(dense_retrieval_enabled=True),
    )
    monkeypatch.setattr(
        retrieval, "dense_embedding_version", lambda: "dense-test"
    )
    monkeypatch.setattr(retrieval, "embed_query", lambda value: [1.0, 0.0])
    question = "Một cách diễn đạt hoàn toàn khác"
    result = retrieve_local(
        question,
        "course_ai_01",
        database_path=seeded_db,
    )
    quality = evaluate_quality(
        result,
        route_query(question, None, None, None),
        None,
        None,
        None,
    )
    assert result["retrieval_mode"] == "dense_and_sparse"
    assert result["documents"][0]["chunk_id"] == "chunk_ai"
    assert result["documents"][0]["dense_score"] == 1.0
    assert quality["status"] == "LOCAL_ANSWERABLE"
