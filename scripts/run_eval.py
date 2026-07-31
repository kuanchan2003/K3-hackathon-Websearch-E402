from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from codebase.backend.ai_service import LOCAL_PROMPT_VERSION
from codebase.backend.config import settings
from codebase.backend.database import db, init_db
from codebase.backend.ingestion import seed_demo_documents
from codebase.backend.orchestrator import handle_query
from codebase.backend.schemas import TutorQuery


ROOT = Path(__file__).resolve().parents[1]


def _load_documents() -> dict[str, dict[str, Any]]:
    seed_demo_documents()
    with db() as connection:
        rows = connection.execute(
            """
            SELECT document_id, file_name, lesson_id, file_hash, content_version,
                   page_count, extraction_method
            FROM course_documents
            WHERE course_id = 'course_ai_01' AND active = 1
            """
        ).fetchall()
    return {row["file_name"]: dict(row) for row in rows}


def _citation_page_pass(
    case: dict[str, Any],
    citations: list[dict[str, Any]],
    expected_document_id: str,
) -> bool:
    local = [
        item
        for item in citations
        if item.get("source_type") == "local_pdf"
        and item.get("document_id") == expected_document_id
    ]
    if case.get("expect_no_local_citations"):
        return not local
    expected_page = case.get("expected_citation_page")
    if expected_page is None:
        return True
    return any(
        item.get("page_start", 0) <= expected_page <= item.get("page_end", 0)
        for item in local
    )


def main() -> None:
    init_db()
    documents = _load_documents()
    cases = json.loads(
        (ROOT / "eval" / "golden_set.json").read_text(encoding="utf-8")
    )
    results: list[dict[str, Any]] = []

    for case in cases:
        document = documents.get(case["document_file"])
        if not document:
            results.append(
                {
                    "id": case["id"],
                    "passed": False,
                    "error": f"Missing document: {case['document_file']}",
                }
            )
            continue
        response = handle_query(
            TutorQuery(
                session_id="eval_session",
                course_id="course_ai_01",
                lesson_id=document["lesson_id"],
                document_id=document["document_id"],
                page_number=case.get("page_number", 1),
                selected_text=case.get("selected_text"),
                message=case["question"],
            ),
            user_id=f"eval_user_{case['id']}",
        )
        scope_pass = response["scope_status"] == case["expected_status"]
        flow_pass = response["status"] == case["expected_response_status"]
        citation_pass = _citation_page_pass(
            case,
            response.get("citations", []),
            document["document_id"],
        )
        no_web_without_consent = not any(
            step.get("stage") == "web_search"
            for step in response.get("trace", [])
        )
        passed = scope_pass and flow_pass and citation_pass and no_web_without_consent
        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "expected_status": case["expected_status"],
                "actual_status": response["scope_status"],
                "expected_response_status": case["expected_response_status"],
                "actual_response_status": response["status"],
                "scope_pass": scope_pass,
                "flow_pass": flow_pass,
                "citation_page_pass": citation_pass,
                "no_web_without_consent": no_web_without_consent,
                "local_confidence": response.get("local_confidence"),
                "citation_count": len(response.get("citations", [])),
                "answer_mode": response.get("answer_mode"),
                "passed": passed,
            }
        )

    total = len(results)
    dimensions = {
        "scope_accuracy": sum(item.get("scope_pass", False) for item in results)
        / total,
        "flow_accuracy": sum(item.get("flow_pass", False) for item in results)
        / total,
        "citation_page_accuracy": sum(
            item.get("citation_page_pass", False) for item in results
        )
        / total,
        "no_web_without_consent_rate": sum(
            item.get("no_web_without_consent", False) for item in results
        )
        / total,
    }
    passed = sum(item.get("passed", False) for item in results)
    output = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "provider": "openrouter",
        "model": settings.openrouter_model,
        "ai_enabled": settings.ai_enabled,
        "prompt_version": LOCAL_PROMPT_VERSION,
        "retrieval_version": "hybrid-dense-sparse-v2",
        "documents": [
            {
                "document_id": item["document_id"],
                "file_name": item["file_name"],
                "file_hash": item["file_hash"],
                "content_version": item["content_version"],
                "extraction_method": item["extraction_method"],
            }
            for item in documents.values()
        ],
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / total, 4),
        "dimensions": {
            key: round(value, 4) for key, value in dimensions.items()
        },
        "results": results,
    }
    target = ROOT / "eval" / "latest_results.json"
    target.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
