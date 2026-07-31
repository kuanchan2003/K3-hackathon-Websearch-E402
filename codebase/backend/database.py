from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import settings


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS course_documents (
    document_id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL,
    module_id TEXT,
    lesson_id TEXT,
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    file_version TEXT NOT NULL,
    content_version TEXT NOT NULL,
    pdf_type TEXT,
    extraction_method TEXT,
    extraction_status TEXT NOT NULL,
    index_status TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 0,
    indexed_chunks INTEGER NOT NULL DEFAULT 0,
    quality_score REAL NOT NULL DEFAULT 0,
    affected_pages TEXT NOT NULL DEFAULT '[]',
    is_official_course_content INTEGER NOT NULL DEFAULT 1,
    access_level TEXT NOT NULL DEFAULT 'enrolled_students',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_document_version
ON course_documents(course_id, file_hash, file_version);

CREATE TABLE IF NOT EXISTS document_pages (
    page_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES course_documents(document_id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    page_type TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    clean_text TEXT NOT NULL,
    markdown TEXT NOT NULL,
    extraction_confidence REAL NOT NULL,
    status TEXT NOT NULL,
    UNIQUE(document_id, page_number)
);

CREATE TABLE IF NOT EXISTS document_chunks (
    chunk_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES course_documents(document_id) ON DELETE CASCADE,
    course_id TEXT NOT NULL,
    module_id TEXT,
    lesson_id TEXT,
    chunk_index INTEGER NOT NULL DEFAULT 1,
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    section TEXT,
    content TEXT NOT NULL,
    content_hash TEXT,
    content_type TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    extraction_confidence REAL NOT NULL,
    embedding_version TEXT NOT NULL,
    embedding_json TEXT,
    content_version TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chunks_scope
ON document_chunks(course_id, lesson_id, document_id, content_version);

CREATE TABLE IF NOT EXISTS crawled_sources (
    source_id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    content_version TEXT NOT NULL,
    language TEXT,
    published_at TEXT,
    crawled_at TEXT NOT NULL,
    authority_score REAL NOT NULL DEFAULT 0.7,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(course_id, canonical_url)
);

CREATE INDEX IF NOT EXISTS idx_crawled_sources_scope
ON crawled_sources(course_id, status, content_version);

CREATE TABLE IF NOT EXISTS crawled_chunks (
    chunk_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES crawled_sources(source_id) ON DELETE CASCADE,
    course_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    section TEXT,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    embedding_version TEXT NOT NULL,
    embedding_json TEXT,
    content_version TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_crawled_chunks_scope
ON crawled_chunks(course_id, source_id, content_version);

CREATE TABLE IF NOT EXISTS tutor_requests (
    request_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    course_id TEXT NOT NULL,
    document_id TEXT,
    page_number INTEGER,
    selected_text TEXT,
    question TEXT NOT NULL,
    intent TEXT,
    scope_status TEXT,
    retrieval_status TEXT,
    local_confidence REAL,
    answer_mode TEXT,
    local_answer TEXT,
    missing_information TEXT NOT NULL DEFAULT '[]',
    web_search_plan_hash TEXT,
    web_search_plan_json TEXT,
    model_version TEXT,
    prompt_version TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS web_consents (
    consent_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES tutor_requests(request_id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    status TEXT NOT NULL,
    scope TEXT NOT NULL,
    query_hash TEXT NOT NULL,
    consumed_at TEXT,
    search_run_id TEXT,
    search_query_hash TEXT,
    plan_version TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_consent_request_user
ON web_consents(request_id, user_id);

CREATE TABLE IF NOT EXISTS web_search_runs (
    run_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL UNIQUE
        REFERENCES tutor_requests(request_id) ON DELETE CASCADE,
    consent_id TEXT NOT NULL
        REFERENCES web_consents(consent_id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    query_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    provider TEXT NOT NULL,
    engine TEXT NOT NULL,
    model TEXT NOT NULL,
    tool_calls INTEGER NOT NULL DEFAULT 0,
    result_count INTEGER NOT NULL DEFAULT 0,
    citation_count INTEGER NOT NULL DEFAULT 0,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    redaction_count INTEGER NOT NULL DEFAULT 0,
    fetch_provider TEXT,
    fetch_count INTEGER NOT NULL DEFAULT 0,
    fetch_success_count INTEGER NOT NULL DEFAULT 0,
    fetch_credits INTEGER NOT NULL DEFAULT 0,
    fetch_cost_unknown_count INTEGER NOT NULL DEFAULT 0,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    error_code TEXT,
    result_json TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_web_search_runs_status
ON web_search_runs(status, started_at);

CREATE INDEX IF NOT EXISTS idx_web_search_runs_user
ON web_search_runs(user_id, started_at);

CREATE TABLE IF NOT EXISTS web_fetch_attempts (
    attempt_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL
        REFERENCES web_search_runs(run_id) ON DELETE CASCADE,
    request_id TEXT NOT NULL
        REFERENCES tutor_requests(request_id) ON DELETE CASCADE,
    candidate_rank INTEGER NOT NULL,
    requested_url TEXT NOT NULL,
    requested_domain TEXT,
    final_url TEXT,
    final_domain TEXT,
    provider TEXT NOT NULL,
    status TEXT NOT NULL,
    error_code TEXT,
    provider_called INTEGER NOT NULL DEFAULT 0,
    provider_status_code INTEGER,
    initial_status_code INTEGER,
    content_type TEXT,
    response_bytes INTEGER,
    content_chars INTEGER NOT NULL DEFAULT 0,
    selected_chars INTEGER NOT NULL DEFAULT 0,
    full_content_hash TEXT,
    selected_content_hash TEXT,
    credits INTEGER,
    render_js INTEGER NOT NULL DEFAULT 0,
    policy_version TEXT,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    UNIQUE(run_id, candidate_rank)
);

CREATE INDEX IF NOT EXISTS idx_web_fetch_attempts_run
ON web_fetch_attempts(run_id, candidate_rank);

CREATE TABLE IF NOT EXISTS retrieved_evidence (
    evidence_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES tutor_requests(request_id) ON DELETE CASCADE,
    source_type TEXT NOT NULL,
    document_id TEXT,
    source_id TEXT,
    chunk_id TEXT,
    page_start INTEGER,
    page_end INTEGER,
    url TEXT,
    canonical_url TEXT,
    domain TEXT,
    title TEXT,
    content_hash TEXT,
    published_at TEXT,
    crawled_at TEXT,
    accessed_at TEXT,
    content_provider TEXT,
    fetch_status TEXT,
    relevance_score REAL,
    authority_score REAL,
    relationship TEXT NOT NULL DEFAULT 'supports',
    answer_evidence_id TEXT,
    selected_for_answer INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT,
    event_type TEXT NOT NULL,
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
"""


DOCUMENT_CHUNK_MIGRATIONS = {
    "module_id": "ALTER TABLE document_chunks ADD COLUMN module_id TEXT",
    "chunk_index": (
        "ALTER TABLE document_chunks "
        "ADD COLUMN chunk_index INTEGER NOT NULL DEFAULT 1"
    ),
    "content_hash": "ALTER TABLE document_chunks ADD COLUMN content_hash TEXT",
    "embedding_json": "ALTER TABLE document_chunks ADD COLUMN embedding_json TEXT",
}

TUTOR_REQUEST_MIGRATIONS = {
    "web_search_plan_hash": (
        "ALTER TABLE tutor_requests ADD COLUMN web_search_plan_hash TEXT"
    ),
    "web_search_plan_json": (
        "ALTER TABLE tutor_requests ADD COLUMN web_search_plan_json TEXT"
    ),
}

EVIDENCE_MIGRATIONS = {
    "source_id": "ALTER TABLE retrieved_evidence ADD COLUMN source_id TEXT",
    "published_at": "ALTER TABLE retrieved_evidence ADD COLUMN published_at TEXT",
    "crawled_at": "ALTER TABLE retrieved_evidence ADD COLUMN crawled_at TEXT",
    "canonical_url": (
        "ALTER TABLE retrieved_evidence ADD COLUMN canonical_url TEXT"
    ),
    "domain": "ALTER TABLE retrieved_evidence ADD COLUMN domain TEXT",
    "content_hash": "ALTER TABLE retrieved_evidence ADD COLUMN content_hash TEXT",
    "relationship": (
        "ALTER TABLE retrieved_evidence "
        "ADD COLUMN relationship TEXT NOT NULL DEFAULT 'supports'"
    ),
    "accessed_at": "ALTER TABLE retrieved_evidence ADD COLUMN accessed_at TEXT",
    "content_provider": (
        "ALTER TABLE retrieved_evidence ADD COLUMN content_provider TEXT"
    ),
    "fetch_status": "ALTER TABLE retrieved_evidence ADD COLUMN fetch_status TEXT",
    "answer_evidence_id": (
        "ALTER TABLE retrieved_evidence ADD COLUMN answer_evidence_id TEXT"
    ),
}

WEB_CONSENT_MIGRATIONS = {
    "consumed_at": "ALTER TABLE web_consents ADD COLUMN consumed_at TEXT",
    "search_run_id": "ALTER TABLE web_consents ADD COLUMN search_run_id TEXT",
    "search_query_hash": (
        "ALTER TABLE web_consents ADD COLUMN search_query_hash TEXT"
    ),
    "plan_version": "ALTER TABLE web_consents ADD COLUMN plan_version TEXT",
}

WEB_SEARCH_RUN_MIGRATIONS = {
    "fetch_provider": "ALTER TABLE web_search_runs ADD COLUMN fetch_provider TEXT",
    "fetch_count": (
        "ALTER TABLE web_search_runs "
        "ADD COLUMN fetch_count INTEGER NOT NULL DEFAULT 0"
    ),
    "fetch_success_count": (
        "ALTER TABLE web_search_runs "
        "ADD COLUMN fetch_success_count INTEGER NOT NULL DEFAULT 0"
    ),
    "fetch_credits": (
        "ALTER TABLE web_search_runs "
        "ADD COLUMN fetch_credits INTEGER NOT NULL DEFAULT 0"
    ),
    "fetch_cost_unknown_count": (
        "ALTER TABLE web_search_runs "
        "ADD COLUMN fetch_cost_unknown_count INTEGER NOT NULL DEFAULT 0"
    ),
}

CRAWLED_SOURCE_MIGRATIONS = {
    "content": "ALTER TABLE crawled_sources ADD COLUMN content TEXT",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db(path: Path | None = None) -> None:
    settings.ensure_directories()
    target = path or settings.database_path
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(target) as connection:
        connection.executescript(SCHEMA)
        existing_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(document_chunks)"
            ).fetchall()
        }
        for column, statement in DOCUMENT_CHUNK_MIGRATIONS.items():
            if column not in existing_columns:
                connection.execute(statement)
        request_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(tutor_requests)"
            ).fetchall()
        }
        for column, statement in TUTOR_REQUEST_MIGRATIONS.items():
            if column not in request_columns:
                connection.execute(statement)
        evidence_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(retrieved_evidence)"
            ).fetchall()
        }
        for column, statement in EVIDENCE_MIGRATIONS.items():
            if column not in evidence_columns:
                connection.execute(statement)
        consent_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(web_consents)"
            ).fetchall()
        }
        for column, statement in WEB_CONSENT_MIGRATIONS.items():
            if column not in consent_columns:
                connection.execute(statement)
        run_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(web_search_runs)"
            ).fetchall()
        }
        for column, statement in WEB_SEARCH_RUN_MIGRATIONS.items():
            if column not in run_columns:
                connection.execute(statement)
        crawled_source_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(crawled_sources)"
            ).fetchall()
        }
        for column, statement in CRAWLED_SOURCE_MIGRATIONS.items():
            if column not in crawled_source_columns:
                connection.execute(statement)


@contextmanager
def db(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    target = path or settings.database_path
    connection = sqlite3.connect(target)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def audit(
    event_type: str,
    stage: str,
    status: str,
    detail: dict[str, Any] | None = None,
    request_id: str | None = None,
    path: Path | None = None,
) -> None:
    with db(path) as connection:
        connection.execute(
            """
            INSERT INTO audit_logs(request_id, event_type, stage, status, detail, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                request_id,
                event_type,
                stage,
                status,
                json.dumps(detail or {}, ensure_ascii=False),
                utc_now(),
            ),
        )
