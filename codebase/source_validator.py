from __future__ import annotations

from urllib.parse import urlparse


TRUSTED_WEB_DOMAINS = [
    "arxiv.org",
    "doi.org",
    "aclanthology.org",
    "openreview.net",
    "papers.neurips.cc",
    "proceedings.mlr.press",
    "research.google",
    "deepmind.google",
    "openai.com",
    "pytorch.org",
    "tensorflow.org",
    "stanford.edu",
    "mit.edu",
    "berkeley.edu",
    "vinuni.edu.vn",
]


def _citation_value(annotation: object, name: str) -> str:
    if isinstance(annotation, dict):
        return str(annotation.get(name, "") or "")
    return str(getattr(annotation, name, "") or "")


def web_citations(response: object) -> list[dict[str, str]]:
    citations: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in getattr(response, "output", []) or []:
        for content in getattr(item, "content", []) or []:
            for annotation in getattr(content, "annotations", []) or []:
                if _citation_value(annotation, "type") != "url_citation":
                    continue
                url = _citation_value(annotation, "url").strip()
                title = _citation_value(annotation, "title").strip() or url
                if url and url not in seen:
                    seen.add(url)
                    citations.append({"title": title, "url": url})
    return citations


def citation_is_trusted(citation: dict[str, str]) -> bool:
    hostname = (urlparse(citation.get("url", "")).hostname or "").lower()
    return any(
        hostname == domain or hostname.endswith(f".{domain}")
        for domain in TRUSTED_WEB_DOMAINS
    )


def rejected_citation_domains(citations: list[dict[str, str]]) -> list[str]:
    return sorted(
        {
            (urlparse(item.get("url", "")).hostname or "unknown").lower()
            for item in citations
        }
    )
