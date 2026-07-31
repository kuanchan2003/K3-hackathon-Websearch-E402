from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from codebase.backend import ingestion
from codebase.backend.database import db, init_db
from codebase.backend.ingestion import ingest_pdf_bytes
from codebase.backend.text_utils import normalize_text


SLIDES_DIR = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "vlearn-pack"
    / "slides"
)


@pytest.fixture(autouse=True)
def _disable_external_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ingestion,
        "settings",
        replace(
            ingestion.settings,
            embeddings_enabled=False,
            openrouter_api_key=None,
        ),
    )


@pytest.mark.parametrize(
    ("file_name", "page_number", "expected_title", "key_phrases"),
    [
        (
            "d1-slide-hackathon.pdf",
            10,
            "LLM là gì? — một bộ não nền, không phải một chatbot",
            (
                "LLM (Large Language Model) là một mô hình ngôn ngữ rất lớn,",
                "Chatbot chỉ là một dạng sản phẩm đóng gói quanh bộ não đó —",
            ),
        ),
        (
            "d1-slide-hackathon.pdf",
            15,
            "Attention: mỗi từ được “nhìn sang” những từ quan trọng khác",
            (
                "Chủ động “quay đầu” nhìn lại các token trước đó trong câu",
                "Đây chính là chữ T trong GPT — và là lý do model hiểu ngữ cảnh "
                "tốt hơn hẳn các thế hệ trước",
                "Video minh họa: Attention in transformers, step-by-step - "
                "3Blue1Brown",
            ),
        ),
        (
            "d2-slide-hackathon.pdf",
            27,
            "Problem Statement cho hệ thống AI",
            (
                "6 YẾU TỐ BÀI TOÁN CỐT LÕI",
                "3 YẾU TỐ QUYẾT ĐỊNH AI",
                "Phương án xử lý khi AI sai sót và quy trình phê duyệt thủ công.",
            ),
        ),
    ],
)
def test_real_slide_layout_text_is_clean_and_indexed(
    tmp_path: Path,
    file_name: str,
    page_number: int,
    expected_title: str,
    key_phrases: tuple[str, ...],
) -> None:
    source = SLIDES_DIR / file_name
    if not source.exists():
        pytest.skip(f"{file_name} is not available")

    database_path = tmp_path / "layout.db"
    storage_dir = tmp_path / "storage"
    init_db(database_path)
    result = ingest_pdf_bytes(
        source.read_bytes(),
        source.name,
        "course_ai_01",
        lesson_id="hackathon",
        database_path=database_path,
        storage_dir=storage_dir,
    )

    assert result["extraction_method"] == "pymupdf_text"
    assert result["index_status"] == "ACTIVE"
    with db(database_path) as connection:
        page = connection.execute(
            """
            SELECT clean_text
            FROM document_pages
            WHERE document_id = ? AND page_number = ?
            """,
            (result["document_id"], page_number),
        ).fetchone()
        chunks = connection.execute(
            """
            SELECT section, content
            FROM document_chunks
            WHERE document_id = ? AND page_start = ?
            ORDER BY chunk_index
            """,
            (result["document_id"], page_number),
        ).fetchall()

    assert page is not None
    assert chunks
    clean_text = page["clean_text"]
    indexed_text = "\n".join(row["content"] for row in chunks)
    assert chunks[0]["section"] == expected_title
    for phrase in key_phrases:
        assert phrase in clean_text
        assert phrase in indexed_text

    normalized_lines = {
        normalize_text(line).upper()
        for line in clean_text.splitlines()
        if normalize_text(line)
    }
    assert "AI IN ACTION - HACKATHON" not in normalized_lines
    assert "AI IN ACTION" not in normalized_lines
    assert "HACKATHON" not in normalized_lines
    assert "AI IN ACTION - HACKATHON" not in indexed_text.upper()
    assert "ĐâychínhlàchữT" not in clean_text
    assert "ĐâychínhlàchữT" not in indexed_text
    assert "ACTION IN" not in clean_text.upper()
    assert "ACTION IN" not in indexed_text.upper()


def test_exact_watermark_filter_preserves_other_rotated_slide_labels() -> None:
    source = SLIDES_DIR / "d1-slide-hackathon.pdf"
    if not source.exists():
        pytest.skip("d1-slide-hackathon.pdf is not available")

    extracted = ingestion._extract_with_pymupdf(source)
    assert extracted is not None
    pages, _ = extracted

    assert "AI IN ACTION - HACKATHON" not in pages[16].clean_text
    assert "test loss ↓" in pages[16].clean_text
    assert "AI IN ACTION - HACKATHON" not in pages[27].clean_text
    assert "1 PROMPT = 4 PHẦN" in pages[27].clean_text


def test_native_block_order_keeps_paragraphs_and_table_rows_together() -> None:
    day_one = SLIDES_DIR / "d1-slide-hackathon.pdf"
    day_two = SLIDES_DIR / "d2-slide-hackathon.pdf"
    if not day_one.exists() or not day_two.exists():
        pytest.skip("Demo slides are not available")

    day_one_result = ingestion._extract_with_pymupdf(day_one)
    day_two_result = ingestion._extract_with_pymupdf(day_two)
    assert day_one_result is not None
    assert day_two_result is not None

    day_one_text = " ".join(day_one_result[0][9].clean_text.split())
    opening_paragraph = (
        "LLM (Large Language Model) là một mô hình ngôn ngữ rất lớn, "
        "thường dựa trên kiến trúc Transformer, được luyện trên hàng "
        "nghìn tỷ mảnh chữ để học cách đoán mảnh chữ tiếp theo trong "
        "ngữ cảnh."
    )
    assert opening_paragraph in day_one_text

    day_two_text = " ".join(day_two_result[0][26].clean_text.split())
    ordered_markers = (
        "Problem Statement cho hệ thống AI",
        "6 YẾU TỐ BÀI TOÁN CỐT LÕI",
        "Actor",
        "Workflow",
        "Bottleneck",
        "3 YẾU TỐ QUYẾT ĐỊNH AI",
        "Điểm AI can thiệp",
        "Rủi ro & HITL",
    )
    positions = [day_two_text.index(marker) for marker in ordered_markers]
    assert positions == sorted(positions)


def test_layout_pipeline_version_forces_reindex_signature() -> None:
    assert ingestion.EXTRACTOR_PIPELINE_VERSION == "pdf-layout-v3"
