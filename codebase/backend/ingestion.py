from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from .config import settings
from .database import audit, db, utc_now
from .embedding_service import (
    SPARSE_EMBEDDING_VERSION,
    dense_embedding_version,
    embed_texts,
)
from .text_utils import normalize_text, semantic_windows, stable_id, tokenize


EXTRACTOR_PIPELINE_VERSION = "pdf-text-v2"
CLEANER_VERSION = "clean-v2"
CHUNKER_VERSION = "semantic-page-v2"


class IngestionError(Exception):
    """A safe, user-facing ingestion error."""


@dataclass
class ExtractedPage:
    page_number: int
    page_type: str
    raw_text: str
    clean_text: str
    markdown: str
    confidence: float
    status: str


def _has_extractable_text(value: str) -> bool:
    return len(value.strip()) >= 2 and any(char.isalnum() for char in value)


def _preferred_extraction_method() -> str:
    try:
        import pymupdf  # type: ignore  # noqa: F401

        return "pymupdf_text"
    except ImportError:
        try:
            import fitz  # type: ignore  # noqa: F401

            return "pymupdf_text"
        except ImportError:
            return "pypdf_text_fallback"


def _content_version(file_hash: str, extraction_method: str) -> str:
    pipeline_signature = (
        f"{file_hash}:{extraction_method}:{EXTRACTOR_PIPELINE_VERSION}:"
        f"{CLEANER_VERSION}:{CHUNKER_VERSION}"
    )
    return hashlib.sha256(pipeline_signature.encode("utf-8")).hexdigest()[:16]


def _build_page(
    page_number: int,
    raw: str,
    *,
    has_images: bool = False,
    extraction_error: bool = False,
    confidence_cap: float = 0.99,
) -> ExtractedPage:
    clean = normalize_text(raw)
    if extraction_error and not _has_extractable_text(clean):
        page_type = "UNKNOWN"
        status = "EXTRACTION_ERROR"
        confidence = 0.0
    elif _has_extractable_text(clean):
        words = len(tokenize(clean))
        page_type = "TEXT"
        status = "EXTRACTED"
        confidence = min(confidence_cap, 0.58 + words / 260)
    else:
        page_type = "IMAGE" if has_images else "EMPTY"
        status = "NO_TEXT_LAYER" if has_images else "EMPTY_PAGE"
        confidence = 0.0
    return ExtractedPage(
        page_number=page_number,
        page_type=page_type,
        raw_text=raw,
        clean_text=clean,
        markdown=clean,
        confidence=confidence,
        status=status,
    )


def _safe_filename(file_name: str) -> str:
    name = Path(file_name).name
    name = re.sub(r"[^a-zA-Z0-9À-ỹ._ -]", "_", name).strip(" .")
    if not name.lower().endswith(".pdf"):
        raise IngestionError("Chỉ chấp nhận file PDF.")
    return name[:180] or "document.pdf"


def _validate_pdf(data: bytes, file_name: str) -> None:
    if not data.startswith(b"%PDF-"):
        raise IngestionError(f"{file_name} không có định dạng PDF hợp lệ.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise IngestionError(
            f"PDF vượt quá giới hạn {settings.max_upload_mb} MB của hệ thống."
        )


def _extract_with_pymupdf(pdf_path: Path) -> tuple[list[ExtractedPage], str] | None:
    try:
        import pymupdf as fitz  # type: ignore
    except ImportError:
        try:
            import fitz  # type: ignore
        except ImportError:
            return None

    pages: list[ExtractedPage] = []
    try:
        document_context = fitz.open(pdf_path)
    except Exception:
        return None

    fallback_reader: PdfReader | None = None
    with document_context as document:
        if document.needs_pass:
            raise IngestionError("PDF được bảo vệ bằng mật khẩu.")
        for index, page in enumerate(document):
            extraction_error = False
            try:
                raw = page.get_text("text", sort=True) or ""
                has_images = bool(page.get_images(full=True))
            except Exception:
                extraction_error = True
                raw = ""
                has_images = False
                try:
                    fallback_reader = fallback_reader or PdfReader(str(pdf_path))
                    fallback_page = fallback_reader.pages[index]
                    raw = fallback_page.extract_text() or ""
                    has_images = bool(getattr(fallback_page, "images", []))
                    extraction_error = False
                except Exception:
                    pass
            pages.append(
                _build_page(
                    index + 1,
                    raw,
                    has_images=has_images,
                    extraction_error=extraction_error,
                )
            )
    return pages, "pymupdf_text"


def _extract_with_pypdf(pdf_path: Path) -> tuple[list[ExtractedPage], str]:
    try:
        reader = PdfReader(str(pdf_path))
    except Exception as exc:
        raise IngestionError("Không thể đọc PDF hoặc file đã bị hỏng.") from exc
    if reader.is_encrypted:
        try:
            unlocked = reader.decrypt("")
        except Exception as exc:
            raise IngestionError("PDF được bảo vệ bằng mật khẩu.") from exc
        if not unlocked:
            raise IngestionError("PDF được bảo vệ bằng mật khẩu.")

    pages: list[ExtractedPage] = []
    for index, page in enumerate(reader.pages):
        extraction_error = False
        try:
            raw = page.extract_text() or ""
        except Exception:
            raw = ""
            extraction_error = True
        try:
            has_images = bool(getattr(page, "images", []))
        except Exception:
            has_images = False
        pages.append(
            _build_page(
                index + 1,
                raw,
                has_images=has_images,
                extraction_error=extraction_error,
                confidence_cap=0.94,
            )
        )
    return pages, "pypdf_text_fallback"


def _classify_pdf(pages: list[ExtractedPage]) -> str:
    text_pages = sum(page.page_type == "TEXT" for page in pages)
    non_text_pages = len(pages) - text_pages
    if not pages or non_text_pages == len(pages):
        return "SCANNED_PDF"
    ratio = text_pages / len(pages)
    if ratio >= 0.85:
        return "TEXT_PDF"
    if ratio <= 0.15:
        return "SCANNED_PDF"
    return "HYBRID_PDF"


def _remove_repeated_furniture(pages: list[ExtractedPage]) -> None:
    """Remove short headers/footers repeated across most pages before indexing."""
    if len(pages) < 3:
        return
    line_counts: Counter[str] = Counter()
    page_lines: dict[int, list[str]] = {}
    for page in pages:
        lines = [
            normalize_text(line)
            for line in page.clean_text.splitlines()
            if normalize_text(line)
        ]
        page_lines[page.page_number] = lines
        line_counts.update(set(lines))
    threshold = max(3, int(len(pages) * 0.55))
    repeated = {
        line
        for line, count in line_counts.items()
        if count >= threshold and len(line) <= 120
    }
    for page in pages:
        cleaned_lines = [
            line
            for line in page_lines.get(page.page_number, [])
            if line not in repeated and not re.fullmatch(r"\d{1,4}", line)
        ]
        page.clean_text = normalize_text("\n".join(cleaned_lines))
        page.markdown = page.clean_text
        if page.status == "EXTRACTED" and not _has_extractable_text(page.clean_text):
            page.page_type = "EMPTY"
            page.status = "EMPTY_AFTER_CLEANING"
            page.confidence = 0.0


def _quality(pages: list[ExtractedPage]) -> tuple[float, list[int], str]:
    if not pages:
        return 0.0, [], "DOCUMENT_UNAVAILABLE"
    valid = [page for page in pages if page.status == "EXTRACTED"]
    affected = [page.page_number for page in pages if page.status != "EXTRACTED"]
    content_ratio = len(valid) / len(pages)
    mean_confidence = (
        sum(page.confidence for page in valid) / len(valid) if valid else 0.0
    )
    quality_score = round(0.7 * content_ratio + 0.3 * mean_confidence, 4)
    if not valid:
        status = (
            "DOCUMENT_UNAVAILABLE"
            if any(page.status == "EXTRACTION_ERROR" for page in pages)
            else "NO_TEXT_LAYER"
        )
    elif affected:
        status = "EXTRACTION_PARTIAL"
    else:
        status = "EXTRACTED"
    return quality_score, affected, status


def _detect_section(text: str, default: str) -> str:
    for line in text.splitlines():
        line = line.strip(" #\t")
        if 4 <= len(line) <= 100 and len(tokenize(line)) <= 14:
            return line
    return default


def _chunk_page(
    document_id: str,
    course_id: str,
    module_id: str | None,
    lesson_id: str | None,
    content_version: str,
    page: ExtractedPage,
) -> list[dict[str, Any]]:
    if page.status != "EXTRACTED" or not page.clean_text:
        return []
    section = _detect_section(page.clean_text, f"Trang {page.page_number}")
    chunks: list[dict[str, Any]] = []
    windows = semantic_windows(
        page.clean_text,
        target_tokens=420,
        max_tokens=520,
        overlap_tokens=60,
    )
    for part, content in enumerate(windows, 1):
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        chunk_id = stable_id(
            "chunk",
            f"{document_id}:{page.page_number}:{part}:{content_hash}",
        )
        chunks.append(
            {
                "chunk_id": chunk_id,
                "document_id": document_id,
                "course_id": course_id,
                "module_id": module_id,
                "lesson_id": lesson_id,
                "chunk_index": part,
                "page_start": page.page_number,
                "page_end": page.page_number,
                "section": section,
                "content": content,
                "content_hash": content_hash,
                "content_type": "page_section",
                "token_count": len(tokenize(content)),
                "extraction_confidence": page.confidence,
                "embedding_version": SPARSE_EMBEDDING_VERSION,
                "embedding_json": None,
                "content_version": content_version,
            }
        )
    return chunks


def _document_summary(value: dict[str, Any]) -> dict[str, Any]:
    affected = value.get("affected_pages") or []
    if isinstance(affected, str):
        try:
            affected = json.loads(affected)
        except json.JSONDecodeError:
            affected = []
    return {
        key: value.get(key)
        for key in (
            "document_id",
            "course_id",
            "module_id",
            "lesson_id",
            "file_name",
            "file_version",
            "content_version",
            "pdf_type",
            "extraction_method",
            "extraction_status",
            "index_status",
            "page_count",
            "indexed_chunks",
            "quality_score",
        )
    } | {"affected_pages": affected}


def ingest_pdf_bytes(
    data: bytes,
    file_name: str,
    course_id: str,
    lesson_id: str | None = None,
    module_id: str | None = None,
    is_official: bool = True,
    *,
    database_path: Path | None = None,
    storage_dir: Path | None = None,
    force_reprocess: bool = False,
) -> dict[str, Any]:
    safe_name = _safe_filename(file_name)
    _validate_pdf(data, safe_name)
    if course_id not in settings.allowed_courses:
        raise IngestionError("Bạn không có quyền thêm tài liệu vào khóa học này.")

    file_hash = hashlib.sha256(data).hexdigest()
    version = "1.0"
    expected_method = _preferred_extraction_method()
    content_version = _content_version(file_hash, expected_method)
    now = utc_now()
    document_id = stable_id("doc", f"{course_id}:{file_hash}:{version}")
    storage_root = storage_dir or settings.storage_dir
    pdf_dir = storage_root / "pdfs"
    extracted_dir = storage_root / "extracted"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    extracted_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = pdf_dir / f"{document_id}.pdf"

    with db(database_path) as connection:
        existing = connection.execute(
            "SELECT * FROM course_documents WHERE document_id = ?", (document_id,)
        ).fetchone()
        dense_chunks = 0
        if existing and settings.dense_retrieval_enabled:
            dense_chunks = connection.execute(
                """
                SELECT COUNT(*) FROM document_chunks
                WHERE document_id = ? AND embedding_version = ?
                  AND embedding_json IS NOT NULL
                """,
                (document_id, dense_embedding_version()),
            ).fetchone()[0]
        if (
            existing
            and existing["index_status"] == "ACTIVE"
            and existing["content_version"] == content_version
            and (
                not settings.dense_retrieval_enabled
                or dense_chunks == existing["indexed_chunks"]
            )
            and not force_reprocess
        ):
            return _document_summary(dict(existing))
        connection.execute(
            """
            INSERT OR REPLACE INTO course_documents(
                document_id, course_id, module_id, lesson_id, file_name, file_path,
                file_hash, file_version, content_version, extraction_status,
                index_status, is_official_course_content, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                document_id,
                course_id,
                module_id,
                lesson_id,
                safe_name,
                str(pdf_path),
                file_hash,
                version,
                content_version,
                "PROCESSING",
                "NOT_READY",
                int(is_official),
                now,
                now,
            ),
        )

    pdf_path.write_bytes(data)
    audit(
        "ingestion",
        "file_validation",
        "success",
        {"document_id": document_id, "file_name": safe_name},
        path=database_path,
    )

    try:
        extracted = _extract_with_pymupdf(pdf_path)
        pages, method = extracted or _extract_with_pypdf(pdf_path)
        content_version = _content_version(file_hash, method)
        _remove_repeated_furniture(pages)
        pdf_type = _classify_pdf(pages)
        quality_score, affected_pages, extraction_status = _quality(pages)
        chunks = [
            chunk
            for page in pages
            for chunk in _chunk_page(
                document_id,
                course_id,
                module_id,
                lesson_id,
                content_version,
                page,
            )
        ]
        for chunk_index, chunk in enumerate(chunks, 1):
            chunk["chunk_index"] = chunk_index

        if chunks and settings.dense_retrieval_enabled:
            try:
                vectors = embed_texts(chunk["content"] for chunk in chunks)
                for chunk, vector in zip(chunks, vectors):
                    chunk["embedding_version"] = dense_embedding_version()
                    chunk["embedding_json"] = json.dumps(
                        vector, separators=(",", ":")
                    )
                audit(
                    "ingestion",
                    "dense_embedding",
                    "success",
                    {
                        "document_id": document_id,
                        "model": settings.embedding_model,
                        "chunk_count": len(chunks),
                    },
                    path=database_path,
                )
            except Exception as exc:
                audit(
                    "ingestion",
                    "dense_embedding",
                    "fallback_sparse",
                    {
                        "document_id": document_id,
                        "error": str(exc)[:500],
                    },
                    path=database_path,
                )
        index_status = "ACTIVE" if chunks else "FAILED"

        with db(database_path) as connection:
            connection.execute(
                "DELETE FROM document_pages WHERE document_id = ?", (document_id,)
            )
            connection.execute(
                "DELETE FROM document_chunks WHERE document_id = ?", (document_id,)
            )
            connection.executemany(
                """
                INSERT INTO document_pages(
                    page_id, document_id, page_number, page_type, raw_text, clean_text,
                    markdown, extraction_confidence, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        stable_id("page", f"{document_id}:{page.page_number}"),
                        document_id,
                        page.page_number,
                        page.page_type,
                        page.raw_text,
                        page.clean_text,
                        page.markdown,
                        page.confidence,
                        page.status,
                    )
                    for page in pages
                ],
            )
            connection.executemany(
                """
                INSERT INTO document_chunks(
                    chunk_id, document_id, course_id, module_id, lesson_id,
                    chunk_index, page_start, page_end, section, content, content_hash,
                    content_type, token_count, extraction_confidence,
                    embedding_version, embedding_json, content_version
                ) VALUES (
                    :chunk_id, :document_id, :course_id, :module_id, :lesson_id,
                    :chunk_index, :page_start, :page_end, :section, :content,
                    :content_hash, :content_type, :token_count,
                    :extraction_confidence, :embedding_version, :embedding_json,
                    :content_version
                )
                """,
                chunks,
            )
            connection.execute(
                """
                UPDATE course_documents SET
                    pdf_type = ?, extraction_method = ?, extraction_status = ?,
                    index_status = ?, page_count = ?, indexed_chunks = ?,
                    quality_score = ?, affected_pages = ?, content_version = ?,
                    updated_at = ?
                WHERE document_id = ?
                """,
                (
                    pdf_type,
                    method,
                    extraction_status,
                    index_status,
                    len(pages),
                    len(chunks),
                    quality_score,
                    json.dumps(affected_pages),
                    content_version,
                    utc_now(),
                    document_id,
                ),
            )

        export = {
            "document_id": document_id,
            "course_id": course_id,
            "module_id": module_id,
            "lesson_id": lesson_id,
            "file_name": safe_name,
            "file_version": version,
            "content_version": content_version,
            "pdf_type": pdf_type,
            "extraction_method": method,
            "extraction_status": extraction_status,
            "index_status": index_status,
            "page_count": len(pages),
            "indexed_chunks": len(chunks),
            "quality_score": quality_score,
            "affected_pages": affected_pages,
        }
        stored_export = {
            **export,
            "pipeline_versions": {
                "extractor": EXTRACTOR_PIPELINE_VERSION,
                "cleaner": CLEANER_VERSION,
                "chunker": CHUNKER_VERSION,
            },
            "pages": [
                {
                    "page_number": page.page_number,
                    "page_type": page.page_type,
                    "status": page.status,
                    "clean_text": page.clean_text,
                    "extraction_confidence": page.confidence,
                }
                for page in pages
            ],
            "chunks": [
                {
                    key: chunk[key]
                    for key in (
                        "chunk_id",
                        "chunk_index",
                        "page_start",
                        "page_end",
                        "section",
                        "content",
                        "content_hash",
                        "token_count",
                        "embedding_version",
                    )
                }
                for chunk in chunks
            ],
        }
        (extracted_dir / f"{document_id}.json").write_text(
            json.dumps(stored_export, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        audit(
            "ingestion",
            "indexing",
            "success" if index_status == "ACTIVE" else "failed",
            export,
            path=database_path,
        )
        return export
    except Exception as exc:
        with db(database_path) as connection:
            connection.execute(
                """
                UPDATE course_documents
                SET extraction_status = 'DOCUMENT_UNAVAILABLE',
                    index_status = 'FAILED', updated_at = ?
                WHERE document_id = ?
                """,
                (utc_now(), document_id),
            )
        audit(
            "ingestion",
            "extraction",
            "failed",
            {"document_id": document_id, "error": str(exc)[:500]},
            path=database_path,
        )
        if isinstance(exc, IngestionError):
            raise
        raise IngestionError("Trích xuất PDF thất bại.") from exc


def ingest_pdf_path(
    source: Path,
    course_id: str,
    lesson_id: str | None = None,
    module_id: str | None = None,
    *,
    database_path: Path | None = None,
    storage_dir: Path | None = None,
    force_reprocess: bool = False,
) -> dict[str, Any]:
    return ingest_pdf_bytes(
        source.read_bytes(),
        source.name,
        course_id,
        lesson_id,
        module_id,
        database_path=database_path,
        storage_dir=storage_dir,
        force_reprocess=force_reprocess,
    )


def seed_demo_documents() -> list[dict[str, Any]]:
    # BASE_DIR is codebase/, so the repository root is one level above it.
    repo_candidates = [
        Path(__file__).resolve().parents[2]
        / "data"
        / "vlearn-pack"
        / "slides"
        / name
        for name in ("d1-slide-hackathon.pdf", "d2-slide-hackathon.pdf")
    ]
    results: list[dict[str, Any]] = []
    for source in repo_candidates:
        if source.exists():
            results.append(
                ingest_pdf_path(
                    source,
                    course_id="course_ai_01",
                    lesson_id="hackathon",
                    module_id="ai-thuc-chien",
                    force_reprocess=True,
                )
            )
    return results
