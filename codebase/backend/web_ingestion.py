from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .config import settings
from .database import audit, db, utc_now
from .embedding_service import (
    SPARSE_EMBEDDING_VERSION,
    dense_embedding_version,
    embed_texts,
)
from .text_utils import normalize_text, semantic_windows, stable_id, tokenize


WEB_CLEANER_VERSION = "web-clean-v1"
WEB_CHUNKER_VERSION = "web-semantic-v1"


class CrawledContentError(ValueError):
    """A safe validation error for content fetched by a separate crawler."""


def canonicalize_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise CrawledContentError("URL nguồn crawl phải dùng HTTP hoặc HTTPS.")
    if parsed.username or parsed.password:
        raise CrawledContentError("URL nguồn crawl không được chứa thông tin đăng nhập.")
    try:
        host = parsed.hostname.encode("idna").decode("ascii").lower()
        port = parsed.port
    except (UnicodeError, ValueError) as exc:
        raise CrawledContentError("URL nguồn crawl không hợp lệ.") from exc
    if port and not (
        (parsed.scheme.lower() == "http" and port == 80)
        or (parsed.scheme.lower() == "https" and port == 443)
    ):
        host = f"{host}:{port}"
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/":
        path = path.rstrip("/")
    query = urlencode(sorted(parse_qsl(parsed.query, keep_blank_values=True)))
    return urlunsplit((parsed.scheme.lower(), host, path, query, ""))


def _section_blocks(content: str, default_title: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    section = default_title
    body: list[str] = []
    for raw_line in content.splitlines():
        line = normalize_text(raw_line)
        heading = re.match(r"^#{1,6}\s+(.+)$", line)
        if heading:
            if body:
                blocks.append((section, normalize_text("\n".join(body))))
                body = []
            section = heading.group(1).strip()[:200] or default_title
        elif line:
            body.append(line)
    if body:
        blocks.append((section, normalize_text("\n".join(body))))
    return blocks or [(default_title, content)]


def _build_chunks(
    source_id: str,
    course_id: str,
    title: str,
    content: str,
    content_version: str,
) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for section, block in _section_blocks(content, title):
        for window in semantic_windows(
            block,
            target_tokens=420,
            max_tokens=520,
            overlap_tokens=60,
        ):
            content_hash = hashlib.sha256(window.encode("utf-8")).hexdigest()
            chunk_index = len(chunks) + 1
            chunks.append(
                {
                    "chunk_id": stable_id(
                        "webchunk",
                        f"{source_id}:{chunk_index}:{content_hash}",
                    ),
                    "source_id": source_id,
                    "course_id": course_id,
                    "chunk_index": chunk_index,
                    "section": section,
                    "content": window,
                    "content_hash": content_hash,
                    "token_count": len(tokenize(window)),
                    "embedding_version": SPARSE_EMBEDDING_VERSION,
                    "embedding_json": None,
                    "content_version": content_version,
                }
            )
    return chunks


def ingest_crawled_content(
    *,
    course_id: str,
    url: str,
    title: str,
    content: str,
    crawled_at: str | None = None,
    published_at: str | None = None,
    language: str | None = None,
    authority_score: float = 0.7,
    database_path: Path | None = None,
) -> dict[str, Any]:
    """Index already-fetched content. This function never performs a network request."""
    if course_id not in settings.allowed_courses:
        raise CrawledContentError("Bạn không có quyền thêm nguồn vào khóa học này.")
    canonical_url = canonicalize_url(url)
    clean_title = normalize_text(title)[:300]
    clean_content = normalize_text(content)
    if not clean_title:
        raise CrawledContentError("Nguồn crawl cần có tiêu đề.")
    if len(clean_content) < 20:
        raise CrawledContentError("Nội dung crawl quá ngắn để lập chỉ mục.")
    if len(content) > settings.crawled_content_max_chars:
        raise CrawledContentError(
            "Nội dung crawl vượt quá giới hạn "
            f"{settings.crawled_content_max_chars} ký tự."
        )
    if not 0.0 <= authority_score <= 1.0:
        raise CrawledContentError("authority_score phải nằm trong khoảng 0 đến 1.")

    content_hash = hashlib.sha256(clean_content.encode("utf-8")).hexdigest()
    version_material = (
        f"{content_hash}:{WEB_CLEANER_VERSION}:{WEB_CHUNKER_VERSION}"
    )
    content_version = hashlib.sha256(
        version_material.encode("utf-8")
    ).hexdigest()[:16]
    source_id = stable_id("websrc", f"{course_id}:{canonical_url}")
    fetched_at = crawled_at or utc_now()
    now = utc_now()

    with db(database_path) as connection:
        existing = connection.execute(
            """
            SELECT * FROM crawled_sources
            WHERE course_id = ? AND canonical_url = ?
            """,
            (course_id, canonical_url),
        ).fetchone()
        dense_chunks = 0
        existing_chunk_count = 0
        if existing:
            existing_chunk_count = connection.execute(
                "SELECT COUNT(*) FROM crawled_chunks WHERE source_id = ?",
                (existing["source_id"],),
            ).fetchone()[0]
        if existing and settings.dense_retrieval_enabled:
            dense_chunks = connection.execute(
                """
                SELECT COUNT(*) FROM crawled_chunks
                WHERE source_id = ? AND embedding_version = ?
                  AND embedding_json IS NOT NULL
                """,
                (existing["source_id"], dense_embedding_version()),
            ).fetchone()[0]
        if (
            existing
            and existing["content_version"] == content_version
            and existing["status"] == "ACTIVE"
            and (
                not settings.dense_retrieval_enabled
                or dense_chunks == existing_chunk_count
            )
        ):
            return {
                "source_id": existing["source_id"],
                "course_id": existing["course_id"],
                "url": existing["url"],
                "title": existing["title"],
                "content_version": existing["content_version"],
                "status": existing["status"],
                "indexed_chunks": existing_chunk_count,
                "crawled_at": existing["crawled_at"],
                "published_at": existing["published_at"],
            }

    chunks = _build_chunks(
        source_id, course_id, clean_title, clean_content, content_version
    )
    if not chunks:
        raise CrawledContentError("Không tạo được chunk từ nội dung crawl.")

    if settings.dense_retrieval_enabled:
        try:
            vectors = embed_texts(chunk["content"] for chunk in chunks)
            for chunk, vector in zip(chunks, vectors):
                chunk["embedding_version"] = dense_embedding_version()
                chunk["embedding_json"] = json.dumps(
                    vector, separators=(",", ":")
                )
            audit(
                "web_crawl_ingestion",
                "dense_embedding",
                "success",
                {
                    "source_id": source_id,
                    "model": settings.embedding_model,
                    "chunk_count": len(chunks),
                },
                path=database_path,
            )
        except Exception as exc:
            audit(
                "web_crawl_ingestion",
                "dense_embedding",
                "fallback_sparse",
                {"source_id": source_id, "error": str(exc)[:500]},
                path=database_path,
            )

    with db(database_path) as connection:
        connection.execute(
            """
            INSERT INTO crawled_sources(
                source_id, course_id, canonical_url, url, title, content,
                content_hash, content_version, language, published_at, crawled_at,
                authority_score, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?)
            ON CONFLICT(course_id, canonical_url) DO UPDATE SET
                url = excluded.url,
                title = excluded.title,
                content = excluded.content,
                content_hash = excluded.content_hash,
                content_version = excluded.content_version,
                language = excluded.language,
                published_at = excluded.published_at,
                crawled_at = excluded.crawled_at,
                authority_score = excluded.authority_score,
                status = 'ACTIVE',
                updated_at = excluded.updated_at
            """,
            (
                source_id,
                course_id,
                canonical_url,
                url,
                clean_title,
                clean_content,
                content_hash,
                content_version,
                language,
                published_at,
                fetched_at,
                authority_score,
                now,
                now,
            ),
        )
        actual_source = connection.execute(
            """
            SELECT source_id FROM crawled_sources
            WHERE course_id = ? AND canonical_url = ?
            """,
            (course_id, canonical_url),
        ).fetchone()["source_id"]
        if actual_source != source_id:
            source_id = actual_source
            for chunk in chunks:
                chunk["source_id"] = source_id
                chunk["chunk_id"] = stable_id(
                    "webchunk",
                    f"{source_id}:{chunk['chunk_index']}:{chunk['content_hash']}",
                )
        connection.execute(
            "DELETE FROM crawled_chunks WHERE source_id = ?", (source_id,)
        )
        connection.executemany(
            """
            INSERT INTO crawled_chunks(
                chunk_id, source_id, course_id, chunk_index, section, content,
                content_hash, token_count, embedding_version, embedding_json,
                content_version
            ) VALUES (
                :chunk_id, :source_id, :course_id, :chunk_index, :section,
                :content, :content_hash, :token_count, :embedding_version,
                :embedding_json, :content_version
            )
            """,
            chunks,
        )

    result = {
        "source_id": source_id,
        "course_id": course_id,
        "url": url,
        "title": clean_title,
        "content_version": content_version,
        "status": "ACTIVE",
        "indexed_chunks": len(chunks),
        "crawled_at": fetched_at,
        "published_at": published_at,
    }
    audit(
        "web_crawl_ingestion",
        "indexing",
        "success",
        result,
        path=database_path,
    )
    return result
