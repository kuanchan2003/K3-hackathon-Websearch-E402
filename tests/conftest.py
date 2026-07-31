from __future__ import annotations

import json
from pathlib import Path

import pytest

from codebase.backend.database import db, init_db, utc_now


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Path:
    database_path = tmp_path / "test.db"
    init_db(database_path)
    now = utc_now()
    documents = [
        (
            "doc_ai",
            "course_ai_01",
            "lesson_attention",
            "attention.pdf",
            "ACTIVE",
            "EXTRACTED",
        ),
        (
            "doc_other",
            "course_other",
            "lesson_secret",
            "private.pdf",
            "ACTIVE",
            "EXTRACTED",
        ),
    ]
    with db(database_path) as connection:
        for document_id, course_id, lesson_id, file_name, index_status, extraction_status in documents:
            connection.execute(
                """
                INSERT INTO course_documents(
                    document_id, course_id, lesson_id, file_name, file_path,
                    file_hash, file_version, content_version, pdf_type,
                    extraction_method, extraction_status, index_status, page_count,
                    indexed_chunks, quality_score, affected_pages,
                    is_official_course_content, active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, '1.0', 'v1', 'TEXT_PDF', 'test',
                          ?, ?, 2, 1, 0.95, '[]', 1, 1, ?, ?)
                """,
                (
                    document_id,
                    course_id,
                    lesson_id,
                    file_name,
                    str(tmp_path / file_name),
                    f"hash-{document_id}",
                    extraction_status,
                    index_status,
                    now,
                    now,
                ),
            )
        connection.execute(
            """
            INSERT INTO document_pages(
                page_id, document_id, page_number, page_type, raw_text, clean_text,
                markdown, extraction_confidence, status
            ) VALUES (
                'page_ai_1', 'doc_ai', 1, 'TEXT', ?, ?, ?, 0.96, 'EXTRACTED'
            )
            """,
            (
                "Self-attention cho phép mỗi token tính trọng số với các token khác.",
                "Self-attention cho phép mỗi token tính trọng số với các token khác.",
                "Self-attention cho phép mỗi token tính trọng số với các token khác.",
            ),
        )
        connection.execute(
            """
            INSERT INTO document_chunks(
                chunk_id, document_id, course_id, lesson_id, page_start, page_end,
                section, content, content_type, token_count, extraction_confidence,
                embedding_version, content_version
            ) VALUES (
                'chunk_ai', 'doc_ai', 'course_ai_01', 'lesson_attention', 1, 1,
                'Self-Attention', ?, 'paragraph', 28, 0.96, 'sparse-ngram-v2', 'v1'
            )
            """,
            (
                "Self-attention cho phép mỗi token tính trọng số với các token khác "
                "trong cùng chuỗi. Cơ chế này tạo biểu diễn có ngữ cảnh.",
            ),
        )
        connection.execute(
            """
            INSERT INTO document_chunks(
                chunk_id, document_id, course_id, lesson_id, page_start, page_end,
                section, content, content_type, token_count, extraction_confidence,
                embedding_version, content_version
            ) VALUES (
                'chunk_private', 'doc_other', 'course_other', 'lesson_secret', 1, 1,
                'Private', 'Mật khẩu nội bộ tuyệt mật.', 'paragraph', 5, 0.99,
                'sparse-ngram-v2', 'v1'
            )
            """
        )
    return database_path
