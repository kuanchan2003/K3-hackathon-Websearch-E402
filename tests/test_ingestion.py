from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfWriter

from codebase.backend.database import db, init_db
from codebase.backend.ingestion import (
    IngestionError,
    _build_page,
    _quality,
    ingest_pdf_bytes,
)


def test_rejects_non_pdf(tmp_path: Path):
    database_path = tmp_path / "test.db"
    init_db(database_path)
    with pytest.raises(IngestionError, match="định dạng PDF"):
        ingest_pdf_bytes(
            b"not a pdf",
            "fake.pdf",
            "course_ai_01",
            database_path=database_path,
            storage_dir=tmp_path / "storage",
        )


def test_rejects_wrong_course_before_indexing(tmp_path: Path):
    database_path = tmp_path / "test.db"
    init_db(database_path)
    with pytest.raises(IngestionError, match="không có quyền"):
        ingest_pdf_bytes(
            b"%PDF-1.4\n%%EOF",
            "sample.pdf",
            "course_other",
            database_path=database_path,
            storage_dir=tmp_path / "storage",
        )
    with db(database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM course_documents").fetchone()[0] == 0


def test_blank_pdf_is_marked_no_text_layer_without_fake_ocr(tmp_path: Path):
    database_path = tmp_path / "test.db"
    init_db(database_path)
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = BytesIO()
    writer.write(buffer)
    result = ingest_pdf_bytes(
        buffer.getvalue(),
        "scan.pdf",
        "course_ai_01",
        database_path=database_path,
        storage_dir=tmp_path / "storage",
    )
    assert result["pdf_type"] == "SCANNED_PDF"
    assert result["extraction_status"] == "NO_TEXT_LAYER"
    assert result["index_status"] == "FAILED"
    assert result["affected_pages"] == [1]


def test_short_text_page_is_extractable_and_not_misclassified_as_scan():
    page = _build_page(1, "Tiêu đề")
    assert page.page_type == "TEXT"
    assert page.status == "EXTRACTED"
    quality, affected, status = _quality([page])
    assert quality > 0
    assert affected == []
    assert status == "EXTRACTED"


def test_mixed_text_and_empty_pages_are_partial_but_indexable():
    text_page = _build_page(1, "Một trang có nội dung hợp lệ.")
    empty_page = _build_page(2, "")
    quality, affected, status = _quality([text_page, empty_page])
    assert 0 < quality < 1
    assert affected == [2]
    assert status == "EXTRACTION_PARTIAL"


def test_real_text_pdf_ingestion_preserves_page_metadata(tmp_path: Path):
    source = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "vlearn-pack"
        / "slides"
        / "d1-slide-hackathon.pdf"
    )
    if not source.exists():
        pytest.skip("Demo PDF is not available")
    database_path = tmp_path / "test.db"
    init_db(database_path)
    result = ingest_pdf_bytes(
        source.read_bytes(),
        source.name,
        "course_ai_01",
        lesson_id="hackathon",
        database_path=database_path,
        storage_dir=tmp_path / "storage",
    )
    assert result["page_count"] == 29
    assert result["indexed_chunks"] >= 29
    assert result["index_status"] == "ACTIVE"
    with db(database_path) as connection:
        first_chunk = connection.execute(
            """
            SELECT document_id, page_start, page_end
            FROM document_chunks WHERE document_id = ? ORDER BY page_start LIMIT 1
            """,
            (result["document_id"],),
        ).fetchone()
    assert first_chunk["document_id"] == result["document_id"]
    assert 1 <= first_chunk["page_start"] <= first_chunk["page_end"] <= 29

    duplicate = ingest_pdf_bytes(
        source.read_bytes(),
        source.name,
        "course_ai_01",
        lesson_id="hackathon",
        database_path=database_path,
        storage_dir=tmp_path / "storage",
    )
    assert duplicate.keys() == result.keys()
    assert "file_path" not in duplicate
    assert "file_hash" not in duplicate
