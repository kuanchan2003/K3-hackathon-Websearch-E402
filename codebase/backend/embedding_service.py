from __future__ import annotations

import math
from typing import Iterable

import httpx

from .config import settings


SPARSE_EMBEDDING_VERSION = "sparse-ngram-v2"


class EmbeddingError(RuntimeError):
    """Raised when the optional dense embedding provider is unavailable."""


def dense_embedding_version() -> str:
    return f"openrouter:{settings.embedding_model}"


def cosine_dense(left: list[float] | None, right: list[float] | None) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    numerator = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return numerator / (left_norm * right_norm)


def _headers() -> dict[str, str]:
    if not settings.openrouter_api_key:
        raise EmbeddingError("Chưa cấu hình OPENROUTER_API_KEY.")
    return {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": settings.openrouter_site_url,
        "X-OpenRouter-Title": settings.openrouter_app_name,
    }


def _embed_batch(texts: list[str], input_type: str) -> list[list[float]]:
    try:
        response = httpx.post(
            f"{settings.openrouter_base_url}/embeddings",
            headers=_headers(),
            json={
                "model": settings.embedding_model,
                "input": texts,
                "input_type": input_type,
            },
            timeout=90.0,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise EmbeddingError(
            "OpenRouter Embeddings trả lỗi HTTP "
            f"{exc.response.status_code}: {exc.response.text[:400]}"
        ) from exc
    except httpx.HTTPError as exc:
        raise EmbeddingError(
            f"Không kết nối được OpenRouter Embeddings: {exc}"
        ) from exc

    payload = response.json()
    rows = sorted(payload.get("data") or [], key=lambda item: item.get("index", 0))
    vectors = [row.get("embedding") for row in rows]
    if len(vectors) != len(texts) or any(not isinstance(vector, list) for vector in vectors):
        raise EmbeddingError("OpenRouter Embeddings trả dữ liệu không hợp lệ.")
    dimensions = len(vectors[0]) if vectors else 0
    if not dimensions or any(len(vector) != dimensions for vector in vectors):
        raise EmbeddingError("Kích thước embedding không nhất quán.")
    try:
        return [
            [float(value) for value in vector]
            for vector in vectors
        ]
    except (TypeError, ValueError) as exc:
        raise EmbeddingError("Embedding chứa giá trị không hợp lệ.") from exc


def embed_texts(
    texts: Iterable[str],
    *,
    input_type: str = "search_document",
    batch_size: int = 64,
) -> list[list[float]]:
    values = [value.strip() for value in texts]
    if not values:
        return []
    if not settings.dense_retrieval_enabled:
        raise EmbeddingError("Dense retrieval chưa được bật hoặc thiếu API key.")
    vectors: list[list[float]] = []
    for start in range(0, len(values), batch_size):
        vectors.extend(_embed_batch(values[start : start + batch_size], input_type))
    return vectors


def embed_query(text: str) -> list[float]:
    return embed_texts([text], input_type="search_query", batch_size=1)[0]
