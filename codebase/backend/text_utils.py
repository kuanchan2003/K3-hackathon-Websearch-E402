from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter
from typing import Iterable


TOKEN_RE = re.compile(r"[a-z0-9À-ỹ]+", re.IGNORECASE)


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "")
    value = value.replace("\u00ad", "").replace("\x00", "")
    value = "".join(
        " " if unicodedata.category(char) == "Co" else char for char in value
    )
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def fold_text(value: str) -> str:
    value = normalize_text(value).lower().replace("đ", "d")
    return "".join(
        char
        for char in unicodedata.normalize("NFD", value)
        if unicodedata.category(char) != "Mn"
    )


def tokenize(value: str) -> list[str]:
    return TOKEN_RE.findall(fold_text(value))


def tokenize_surface(value: str) -> list[str]:
    """Tokenize while preserving Vietnamese diacritics for exact retrieval."""
    return TOKEN_RE.findall(normalize_text(value).lower())


def stable_id(prefix: str, value: str, length: int = 18) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]
    return f"{prefix}_{digest}"


def cosine_sparse(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    shared = set(a).intersection(b)
    numerator = sum(a[key] * b[key] for key in shared)
    left = math.sqrt(sum(value * value for value in a.values()))
    right = math.sqrt(sum(value * value for value in b.values()))
    return numerator / (left * right) if left and right else 0.0


def hashed_features(value: str) -> Counter[str]:
    tokens = tokenize(value)
    features: Counter[str] = Counter(tokens)
    features.update(
        f"{tokens[index]}::{tokens[index + 1]}"
        for index in range(max(0, len(tokens) - 1))
    )
    folded = " ".join(tokens)
    features.update(
        f"char3:{folded[index:index + 3]}"
        for index in range(max(0, len(folded) - 2))
        if " " not in folded[index:index + 3]
    )
    return features


def sentence_split(value: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+|\n+", normalize_text(value))
    return [part.strip() for part in parts if len(part.strip()) >= 20]


def semantic_windows(
    value: str,
    *,
    target_tokens: int = 420,
    max_tokens: int = 520,
    overlap_tokens: int = 60,
) -> list[str]:
    """Split text near sentence boundaries while retaining a small word overlap."""
    normalized = normalize_text(value)
    if not normalized:
        return []

    raw_segments = sentence_split(normalized)
    if not raw_segments:
        raw_segments = [normalized]

    segments: list[str] = []
    for segment in raw_segments:
        words = segment.split()
        if len(tokenize(segment)) <= max_tokens:
            segments.append(segment)
            continue
        step = max(1, max_tokens - overlap_tokens)
        for start in range(0, len(words), step):
            part = " ".join(words[start : start + max_tokens]).strip()
            if part:
                segments.append(part)
            if start + max_tokens >= len(words):
                break

    windows: list[str] = []
    current: list[str] = []
    current_size = 0
    for segment in segments:
        segment_size = max(1, len(tokenize(segment)))
        if (
            current
            and current_size + segment_size > max_tokens
            and current_size >= max(40, int(target_tokens * 0.6))
        ):
            completed = normalize_text(" ".join(current))
            windows.append(completed)
            overlap = completed.split()[-overlap_tokens:] if overlap_tokens else []
            current = [" ".join(overlap)] if overlap else []
            current_size = len(tokenize(current[0])) if current else 0
        current.append(segment)
        current_size += segment_size

    if current:
        completed = normalize_text(" ".join(current))
        if completed and (not windows or completed != windows[-1]):
            windows.append(completed)
    return windows


def unique_preserving(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result
