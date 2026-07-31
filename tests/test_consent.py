from datetime import datetime, timedelta, timezone

from codebase.backend.database import db
from codebase.backend import orchestrator
from codebase.backend.orchestrator import handle_consent, handle_query
from codebase.backend.schemas import ConsentDecision, TutorQuery


def freshness_query():
    return TutorQuery(
        session_id="sess_test",
        course_id="course_ai_01",
        lesson_id="lesson_attention",
        document_id="doc_ai",
        page_number=1,
        message="Ứng dụng self-attention mới nhất năm 2026 là gì?",
    )


def test_web_is_not_called_before_consent(seeded_db):
    response = handle_query(freshness_query(), "student_1", database_path=seeded_db)
    assert response["status"] == "consent_required"
    with db(seeded_db) as connection:
        count = connection.execute("SELECT COUNT(*) FROM web_consents").fetchone()[0]
    assert count == 0


def test_denied_consent_returns_local_limited_answer(seeded_db):
    response = handle_query(freshness_query(), "student_1", database_path=seeded_db)
    denied = handle_consent(
        ConsentDecision(request_id=response["request_id"], decision="denied"),
        "student_1",
        database_path=seeded_db,
    )
    assert denied["status"] == "answered"
    assert denied["answer_mode"] == "local_limited"
    assert denied["trace"][-1]["status"] == "not_called"


def test_consent_cannot_be_reused_by_another_user(seeded_db):
    response = handle_query(freshness_query(), "student_1", database_path=seeded_db)
    invalid = handle_consent(
        ConsentDecision(request_id=response["request_id"], decision="granted"),
        "student_2",
        database_path=seeded_db,
    )
    assert invalid["scope_status"] == "CONSENT_INVALID"


def test_out_of_scope_does_not_cite_irrelevant_local_chunks(seeded_db):
    response = handle_query(
        TutorQuery(
            session_id="sess_oos",
            course_id="course_ai_01",
            lesson_id="lesson_attention",
            document_id="doc_ai",
            page_number=1,
            message="Công thức nấu phở bò gồm những nguyên liệu nào?",
        ),
        "student_1",
        database_path=seeded_db,
    )
    assert response["scope_status"] == "OUT_OF_SCOPE"
    assert response["status"] == "consent_required"
    assert response["citations"] == []


def test_granted_consent_runs_web_once_and_separates_sources(
    seeded_db, monkeypatch
):
    def fake_web_answer(
        question, local_context, local_evidence, *, search_plan=None
    ):
        assert "khía cạnh còn thiếu" in local_context
        assert search_plan and search_plan["query_hash"]
        return (
            "### Điểm mới\nNguồn ngoài có cập nhật.",
            [
                {
                    "source_type": "web",
                    "url": "https://example.edu/update",
                    "title": "Update",
                }
            ],
            "openrouter_web:openai/gpt-4o-mini",
        )

    monkeypatch.setattr(orchestrator, "generate_web_answer", fake_web_answer)
    response = handle_query(freshness_query(), "student_1", database_path=seeded_db)
    granted = handle_consent(
        ConsentDecision(request_id=response["request_id"], decision="granted"),
        "student_1",
        database_path=seeded_db,
    )
    assert granted["status"] == "answered"
    assert granted["answer_mode"] == "local_plus_web"
    assert granted["answer"].count("## Theo tài liệu VLearn") == 1
    assert granted["answer"].count("## Thông tin tham khảo bên ngoài") == 1
    assert any(item["source_type"] == "web" for item in granted["citations"])

    replay = handle_consent(
        ConsentDecision(request_id=response["request_id"], decision="granted"),
        "student_1",
        database_path=seeded_db,
    )
    assert replay["status"] == "answered"
    assert replay["answer"] == granted["answer"]


def test_expired_request_cannot_receive_new_consent(seeded_db):
    response = handle_query(freshness_query(), "student_1", database_path=seeded_db)
    expired = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    with db(seeded_db) as connection:
        connection.execute(
            "UPDATE tutor_requests SET created_at = ? WHERE request_id = ?",
            (expired, response["request_id"]),
        )
    result = handle_consent(
        ConsentDecision(request_id=response["request_id"], decision="granted"),
        "student_1",
        database_path=seeded_db,
    )
    assert result["scope_status"] == "CONSENT_EXPIRED"


def test_retrieval_exception_is_not_misclassified_as_out_of_scope(
    seeded_db, monkeypatch
):
    def fail_retrieval(*args, **kwargs):
        raise RuntimeError("vector index unavailable")

    monkeypatch.setattr(orchestrator, "retrieve_local", fail_retrieval)
    response = handle_query(
        TutorQuery(
            session_id="sess_failure",
            course_id="course_ai_01",
            document_id="doc_ai",
            page_number=1,
            message="Self-attention là gì?",
        ),
        "student_1",
        database_path=seeded_db,
    )
    assert response["scope_status"] == "RETRIEVAL_FAILURE"
    assert response["status"] == "system_error"


def test_followup_question_uses_same_session_context(seeded_db):
    first = handle_query(
        TutorQuery(
            session_id="sess_followup",
            course_id="course_ai_01",
            document_id="doc_ai",
            page_number=1,
            message="Self-attention tính trọng số giữa các token như thế nào?",
        ),
        "student_1",
        database_path=seeded_db,
    )
    assert first["status"] == "answered"

    followup = handle_query(
        TutorQuery(
            session_id="sess_followup",
            course_id="course_ai_01",
            message="Nó tạo biểu diễn gì?",
        ),
        "student_1",
        database_path=seeded_db,
    )
    conversation_stage = next(
        step
        for step in followup["trace"]
        if step["stage"] == "conversation_context"
    )
    assert conversation_stage["status"] == "used"
    assert followup["status"] == "answered"
    assert followup["scope_status"] == "LOCAL_ANSWERABLE"
