from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from codebase.backend import ai_service, orchestrator, retrieval
from codebase.backend.config import settings as configured_settings
from codebase.backend.database import db, init_db, utc_now
from codebase.backend.retrieval import (
    evaluate_quality,
    retrieve_local,
    route_query,
)
from codebase.backend.schemas import TutorQuery


D2_PAGE_27_TEXT = """
6 YẾU TỐ BÀI TOÁN CỐT LÕI
Actor đối tượng ảnh hưởng: Đối tượng trực tiếp chịu ảnh hưởng bởi vấn đề.
Workflow quy trình hiện tại: Quy trình vận hành hiện tại gồm các bước cụ thể nào?
Bottleneck nút thắt: Khâu nào gặp tình trạng chậm trễ, sai sót, lặp lại?
Impact tác động: Tổn thất lượng hóa bằng thời gian, chi phí, SLA hoặc chất lượng.
Success Metric chỉ số thành công: Chỉ số cụ thể để xác định sự cải thiện.
Boundary ranh giới: AI không được làm gì; khâu nào bắt buộc có con người.

3 YẾU TỐ QUYẾT ĐỊNH AI
Điểm AI can thiệp — decision · entry: AI hỗ trợ ở bước cụ thể nào?
Mức chọn — decision · level: Rule / Workflow / Agent?
Rủi ro & HITL — decision · safety: Xử lý khi AI sai và phê duyệt thủ công.

Problem Statement cho hệ thống AI gồm 6 yếu tố bài toán cốt lõi và 3 yếu tố
quyết định AI.
""".strip()


@pytest.fixture()
def summary_db(tmp_path: Path) -> Path:
    database_path = tmp_path / "summary.db"
    init_db(database_path)
    now = utc_now()
    with db(database_path) as connection:
        for document_id, file_name, indexed_chunks in (
            ("doc_d1", "d1-slide-hackathon.pdf", 1),
            ("doc_d2", "d2-slide-hackathon.pdf", 10),
        ):
            connection.execute(
                """
                INSERT INTO course_documents(
                    document_id, course_id, lesson_id, file_name, file_path,
                    file_hash, file_version, content_version, pdf_type,
                    extraction_method, extraction_status, index_status,
                    page_count, indexed_chunks, quality_score, affected_pages,
                    is_official_course_content, active, created_at, updated_at
                ) VALUES (
                    ?, 'course_ai_01', 'lesson_hackathon', ?, ?, ?,
                    '1.0', 'v1', 'TEXT_PDF', 'pymupdf_text', 'EXTRACTED',
                    'ACTIVE', 29, ?, 0.98, '[]', 1, 1, ?, ?
                )
                """,
                (
                    document_id,
                    file_name,
                    str(tmp_path / file_name),
                    f"hash-{document_id}",
                    indexed_chunks,
                    now,
                    now,
                ),
            )

        connection.execute(
            """
            INSERT INTO document_pages(
                page_id, document_id, page_number, page_type, raw_text,
                clean_text, markdown, extraction_confidence, status
            ) VALUES (
                'page_d1_27', 'doc_d1', 27, 'TEXT', ?, ?, ?, 0.99, 'EXTRACTED'
            )
            """,
            (
                "Tóm tắt slide trang này: bí mật chỉ có trong Day 1.",
                "Tóm tắt slide trang này: bí mật chỉ có trong Day 1.",
                "Tóm tắt slide trang này: bí mật chỉ có trong Day 1.",
            ),
        )
        connection.execute(
            """
            INSERT INTO document_chunks(
                chunk_id, document_id, course_id, lesson_id, page_start,
                page_end, section, content, content_type, token_count,
                extraction_confidence, embedding_version, content_version
            ) VALUES (
                'chunk_d1_27', 'doc_d1', 'course_ai_01',
                'lesson_hackathon', 27, 27, 'Day 1', ?,
                'paragraph', 12, 0.99, 'sparse-ngram-v2', 'v1'
            )
            """,
            ("Tóm tắt slide trang này: bí mật chỉ có trong Day 1.",),
        )

        representative_pages = list(range(1, 10)) + [27]
        for page_number in representative_pages:
            clean_text = (
                D2_PAGE_27_TEXT
                if page_number == 27
                else (
                    f"Nội dung Day 2 trang {page_number}. "
                    f"Chủ đề đại diện số {page_number} của tài liệu hackathon."
                )
            )
            chunk_text = (
                "Chunk cũ của trang 27 bị cắt và không chứa Problem Statement."
                if page_number == 27
                else clean_text
            )
            connection.execute(
                """
                INSERT INTO document_pages(
                    page_id, document_id, page_number, page_type, raw_text,
                    clean_text, markdown, extraction_confidence, status
                ) VALUES (?, 'doc_d2', ?, 'TEXT', ?, ?, ?, 0.99, 'EXTRACTED')
                """,
                (
                    f"page_d2_{page_number}",
                    page_number,
                    clean_text,
                    clean_text,
                    clean_text,
                ),
            )
            connection.execute(
                """
                INSERT INTO document_chunks(
                    chunk_id, document_id, course_id, lesson_id, page_start,
                    page_end, section, content, content_type, token_count,
                    extraction_confidence, embedding_version, content_version,
                    chunk_index
                ) VALUES (
                    ?, 'doc_d2', 'course_ai_01', 'lesson_hackathon', ?, ?,
                    ?, ?, 'paragraph', 30, 0.99, 'sparse-ngram-v2', 'v1', ?
                )
                """,
                (
                    f"chunk_d2_{page_number}",
                    page_number,
                    page_number,
                    f"Day 2 - trang {page_number}",
                    chunk_text,
                    page_number,
                ),
            )
    return database_path


@pytest.fixture(autouse=True)
def disable_external_apis(monkeypatch: pytest.MonkeyPatch) -> None:
    offline_settings = replace(
        configured_settings,
        allowed_courses=("course_ai_01",),
        openrouter_api_key=None,
        embeddings_enabled=False,
        web_search_enabled=False,
        scrapingbee_api_key=None,
    )
    monkeypatch.setattr(retrieval, "settings", offline_settings)
    monkeypatch.setattr(ai_service, "settings", offline_settings)
    monkeypatch.setattr(orchestrator, "settings", offline_settings)

    def unexpected_network_call(*args, **kwargs):
        raise AssertionError("Không được gọi API ngoài trong test tóm tắt local.")

    monkeypatch.setattr(ai_service, "_openrouter_chat", unexpected_network_call)


@pytest.mark.parametrize(
    "question",
    (
        "Tóm tắt trang này giúp tôi",
        "Tóm tắt slide này",
        "Tom tat slide nay",
        "Summarize this slide",
    ),
)
def test_page_summary_reads_exact_extracted_page_and_bypasses_quality_thresholds(
    summary_db: Path,
    question: str,
) -> None:
    router = route_query(question, None, "doc_d2", 27)
    result = retrieve_local(
        question,
        "course_ai_01",
        document_id="doc_d2",
        page_number=27,
        database_path=summary_db,
    )
    quality = evaluate_quality(result, router, "doc_d2", 27, None)

    assert router["intent"] == "summarize_page"
    assert router["keywords"] == []
    assert result["retrieval_mode"] == "direct_page"
    assert result["page_context_used"] is True
    assert result["top_score"] == 1.0
    assert result["coverage_score"] == 1.0
    assert len(result["documents"]) == 1
    assert result["documents"][0]["document_id"] == "doc_d2"
    assert result["documents"][0]["page_start"] == 27
    assert result["documents"][0]["page_end"] == 27
    assert result["documents"][0]["text"] == D2_PAGE_27_TEXT
    assert quality["status"] == "LOCAL_ANSWERABLE"
    assert quality["web_search_recommended"] is False


def test_document_id_strictly_filters_chunks_within_same_course(
    summary_db: Path,
) -> None:
    result = retrieve_local(
        "Bí mật chỉ có trong Day 1",
        "course_ai_01",
        document_id="doc_d2",
        database_path=summary_db,
    )

    assert result["documents"]
    assert {item["document_id"] for item in result["documents"]} == {"doc_d2"}
    assert all(item["chunk_id"] != "chunk_d1_27" for item in result["documents"])


@pytest.mark.parametrize(
    "question",
    (
        "Tóm tắt toàn bộ tài liệu này",
        "Tóm tắt tài liệu",
        "Tóm tắt PDF",
        "Tóm tắt bộ slide",
    ),
)
def test_whole_document_summary_uses_representative_pages_even_when_ui_sends_page(
    summary_db: Path,
    question: str,
) -> None:
    router = route_query(question, None, "doc_d2", 27)
    result = retrieve_local(
        question,
        "course_ai_01",
        document_id="doc_d2",
        page_number=27,
        database_path=summary_db,
        top_k=8,
    )
    quality = evaluate_quality(result, router, "doc_d2", 27, None)
    pages = [item["page_start"] for item in result["documents"]]

    assert router["intent"] == "summarize_document"
    assert result["summary_target"] == "document"
    assert result["retrieval_mode"] == "representative_document"
    assert len(pages) == 5
    assert pages[0] == 1
    assert pages[-1] == 27
    assert len(set(pages)) == 5
    assert result["coverage_score"] == 1.0
    assert {item["document_id"] for item in result["documents"]} == {"doc_d2"}
    assert quality["status"] == "LOCAL_ANSWERABLE"
    assert quality["web_search_recommended"] is False


def test_handle_query_returns_local_pdf_answer_and_page_27_citation(
    summary_db: Path,
) -> None:
    response = orchestrator.handle_query(
        TutorQuery(
            session_id="summary-session",
            course_id="course_ai_01",
            lesson_id="lesson_hackathon",
            document_id="doc_d2",
            page_number=27,
            message="Tóm tắt slide này",
            web_search=True,
            use_crawled_content=True,
        ),
        "student_summary",
        database_path=summary_db,
    )

    assert response["status"] == "answered"
    assert response["scope_status"] == "LOCAL_ANSWERABLE"
    assert response["answer_mode"] == "local_pdf_only"
    assert response["ai_mode"] == "deterministic"
    assert "Actor" in response["answer"]
    assert "Workflow" in response["answer"]
    assert "Bottleneck" in response["answer"]
    assert len(response["citations"]) == 1
    citation = response["citations"][0]
    assert citation["source_type"] == "local_pdf"
    assert citation["document_id"] == "doc_d2"
    assert citation["chunk_id"] == "page_d2_27"
    assert citation["page_start"] == 27
    assert citation["page_end"] == 27
    assert not any(
        item["stage"] in {"crawled_content_retrieval", "web_search"}
        for item in response["trace"]
    )


@pytest.mark.parametrize(
    ("document_id", "page_number"),
    (
        (None, 27),
        ("doc_d2", None),
        (None, None),
    ),
)
def test_page_summary_without_complete_document_page_context_clarifies(
    summary_db: Path,
    document_id: str | None,
    page_number: int | None,
) -> None:
    response = orchestrator.handle_query(
        TutorQuery(
            session_id="missing-context-session",
            course_id="course_ai_01",
            lesson_id="lesson_hackathon",
            document_id=document_id,
            page_number=page_number,
            message="Tom tat slide nay",
            web_search=True,
            use_crawled_content=True,
        ),
        "student_summary",
        database_path=summary_db,
    )

    assert response["status"] == "clarification_required"
    assert response["scope_status"] == "AMBIGUOUS"
    assert response["citations"] == []
    assert response["answer_mode"] == "clarification"
    assert not any(
        item["stage"] in {"crawled_content_retrieval", "web_search"}
        for item in response["trace"]
    )


def test_selected_text_summary_uses_selection_instead_of_whole_page(
    summary_db: Path,
) -> None:
    selected = (
        "Rủi ro & HITL — decision · safety: Xử lý khi AI sai "
        "và phê duyệt thủ công."
    )
    response = orchestrator.handle_query(
        TutorQuery(
            session_id="selection-session",
            course_id="course_ai_01",
            lesson_id="lesson_hackathon",
            document_id="doc_d2",
            page_number=27,
            selected_text=selected,
            message="Tóm tắt đoạn đã chọn",
            web_search=False,
            use_crawled_content=False,
        ),
        "student_summary",
        database_path=summary_db,
    )

    assert response["status"] == "answered"
    assert response["scope_status"] == "LOCAL_ANSWERABLE"
    assert response["answer_mode"] == "local_pdf_only"
    assert "Rủi ro & HITL" in response["answer"]
    assert "Actor đối tượng ảnh hưởng" not in response["answer"]
    assert response["citations"][0]["document_id"] == "doc_d2"
    assert response["citations"][0]["page_start"] == 27


def test_stale_or_forged_selection_cannot_become_pdf_evidence(
    summary_db: Path,
) -> None:
    stale_selection = "Nội dung do client tự gửi và không có trong PDF."

    page_response = orchestrator.handle_query(
        TutorQuery(
            session_id="stale-selection-page",
            course_id="course_ai_01",
            document_id="doc_d2",
            page_number=27,
            selected_text=stale_selection,
            message="Tóm tắt slide này",
            web_search=False,
            use_crawled_content=False,
        ),
        "student_summary",
        database_path=summary_db,
    )
    assert page_response["status"] == "answered"
    assert "Actor" in page_response["answer"]
    assert stale_selection not in page_response["answer"]

    selection_response = orchestrator.handle_query(
        TutorQuery(
            session_id="forged-selection",
            course_id="course_ai_01",
            document_id="doc_d2",
            page_number=27,
            selected_text=stale_selection,
            message="Tóm tắt đoạn đã chọn",
            web_search=True,
            use_crawled_content=True,
        ),
        "student_summary",
        database_path=summary_db,
    )
    assert selection_response["status"] == "clarification_required"
    assert selection_response["scope_status"] == "AMBIGUOUS"
    assert selection_response["citations"] == []
    assert "web_search_plan" not in selection_response


def test_missing_scoped_document_never_falls_back_to_web(
    summary_db: Path,
) -> None:
    response = orchestrator.handle_query(
        TutorQuery(
            session_id="missing-document",
            course_id="course_ai_01",
            document_id="doc_not_in_course",
            page_number=27,
            message="Tóm tắt trang này",
            web_search=True,
            use_crawled_content=True,
        ),
        "student_summary",
        database_path=summary_db,
    )

    assert response["status"] == "clarification_required"
    assert response["scope_status"] == "AMBIGUOUS"
    assert response["citations"] == []
    assert "web_search_plan" not in response


def test_partial_document_summary_discloses_extraction_failure_without_web(
    summary_db: Path,
) -> None:
    with db(summary_db) as connection:
        connection.execute(
            """
            UPDATE course_documents
            SET extraction_status = 'EXTRACTION_PARTIAL',
                affected_pages = '[10, 11]'
            WHERE document_id = 'doc_d2'
            """
        )
    response = orchestrator.handle_query(
        TutorQuery(
            session_id="partial-document",
            course_id="course_ai_01",
            document_id="doc_d2",
            page_number=27,
            message="Tóm tắt tài liệu",
            web_search=True,
            use_crawled_content=True,
        ),
        "student_summary",
        database_path=summary_db,
    )

    assert response["status"] == "document_error"
    assert response["scope_status"] == "EXTRACTION_FAILURE"
    assert response["affected_pages"] == [10, 11]
    assert response["citations"] == []
    assert "web_search_plan" not in response
