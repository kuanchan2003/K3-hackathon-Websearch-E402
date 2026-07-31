from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BASE_DIR.parent
load_dotenv(REPO_DIR / ".env", override=False)


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _bounded_int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return min(max(value, minimum), maximum)


def _csv_env(name: str, default: str = "") -> tuple[str, ...]:
    return tuple(
        item.strip().lower().lstrip(".")
        for item in os.getenv(name, default).split(",")
        if item.strip()
    )


def _bounded_float_env(
    name: str, default: float, minimum: float, maximum: float
) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return min(max(value, minimum), maximum)


@dataclass(frozen=True)
class Settings:
    app_name: str = "VLearn Deep Dive"
    app_version: str = "1.3.0"
    database_path: Path = Path(
        os.getenv("VLEARN_DATABASE_PATH", str(BASE_DIR / "storage" / "vlearn.db"))
    )
    storage_dir: Path = Path(
        os.getenv("VLEARN_STORAGE_DIR", str(BASE_DIR / "storage"))
    )
    max_upload_mb: int = int(os.getenv("VLEARN_MAX_UPLOAD_MB", "50"))
    openrouter_model: str = os.getenv(
        "OPENROUTER_MODEL", "openai/gpt-4o-mini"
    )
    openrouter_api_key: str | None = os.getenv("OPENROUTER_API_KEY")
    openrouter_base_url: str = os.getenv(
        "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
    ).rstrip("/")
    openrouter_site_url: str = os.getenv(
        "OPENROUTER_SITE_URL", "http://localhost:8000"
    )
    openrouter_app_name: str = os.getenv(
        "OPENROUTER_APP_NAME", "VLearn Deep Dive"
    )
    openrouter_data_collection: str = os.getenv(
        "OPENROUTER_DATA_COLLECTION", "deny"
    ).strip().lower()
    openrouter_zdr: bool = _bool_env("OPENROUTER_ZDR", False)
    embedding_model: str = os.getenv(
        "OPENROUTER_EMBEDDING_MODEL", "openai/text-embedding-3-small"
    )
    embeddings_enabled: bool = _bool_env("RAG_EMBEDDINGS_ENABLED", True)
    rag_top_k: int = int(os.getenv("RAG_TOP_K", "8"))
    rag_context_max_chars: int = int(
        os.getenv("RAG_CONTEXT_MAX_CHARS", "18000")
    )
    crawled_content_max_chars: int = int(
        os.getenv("CRAWLED_CONTENT_MAX_CHARS", "500000")
    )
    crawled_freshness_days: int = int(
        os.getenv("CRAWLED_FRESHNESS_DAYS", "180")
    )
    web_search_enabled: bool = _bool_env("WEB_SEARCH_ENABLED", False)
    web_search_kill_switch: bool = _bool_env("WEB_SEARCH_KILL_SWITCH", False)
    web_search_engine: str = os.getenv("WEB_SEARCH_ENGINE", "exa").strip().lower()
    web_search_max_results: int = _bounded_int_env(
        "WEB_SEARCH_MAX_RESULTS", 5, 1, 10
    )
    web_search_max_characters: int = _bounded_int_env(
        "WEB_SEARCH_MAX_CHARACTERS", 2500, 500, 10_000
    )
    web_search_allowed_domains: tuple[str, ...] = _csv_env(
        "WEB_SEARCH_ALLOWED_DOMAINS"
    )
    web_search_excluded_domains: tuple[str, ...] = _csv_env(
        "WEB_SEARCH_EXCLUDED_DOMAINS"
    )
    web_search_require_https: bool = _bool_env("WEB_SEARCH_REQUIRE_HTTPS", True)
    web_search_min_authority: float = _bounded_float_env(
        "WEB_SEARCH_MIN_AUTHORITY", 0.45, 0.0, 1.0
    )
    web_search_max_runs_per_hour: int = _bounded_int_env(
        "WEB_SEARCH_MAX_RUNS_PER_HOUR", 10, 1, 100
    )
    scrapingbee_api_key: str | None = os.getenv("SCRAPINGBEE_API_KEY")
    scrapingbee_base_url: str = os.getenv(
        "SCRAPINGBEE_BASE_URL", "https://app.scrapingbee.com/api/v1"
    ).rstrip("/")
    scrapingbee_required: bool = _bool_env("SCRAPINGBEE_REQUIRED", False)
    scrapingbee_render_js: bool = _bool_env("SCRAPINGBEE_RENDER_JS", False)
    scrapingbee_dns_validation: bool = _bool_env(
        "SCRAPINGBEE_DNS_VALIDATION", True
    )
    scrapingbee_timeout_ms: int = _bounded_int_env(
        "SCRAPINGBEE_TIMEOUT_MS", 15_000, 1_000, 30_000
    )
    scrapingbee_max_pages: int = _bounded_int_env(
        "SCRAPINGBEE_MAX_PAGES", 3, 1, 5
    )
    scrapingbee_max_content_chars: int = _bounded_int_env(
        "SCRAPINGBEE_MAX_CONTENT_CHARS", 20_000, 2_000, 100_000
    )
    web_evidence_max_chars: int = _bounded_int_env(
        "WEB_EVIDENCE_MAX_CHARS", 4_000, 1_000, 10_000
    )
    allowed_courses: tuple[str, ...] = tuple(
        item.strip()
        for item in os.getenv("VLEARN_ALLOWED_COURSES", "course_ai_01").split(",")
        if item.strip()
    )
    consent_ttl_minutes: int = _bounded_int_env(
        "CONSENT_TTL_MINUTES", 30, 1, 120
    )

    @property
    def pdf_dir(self) -> Path:
        return self.storage_dir / "pdfs"

    @property
    def extracted_dir(self) -> Path:
        return self.storage_dir / "extracted"

    @property
    def ai_enabled(self) -> bool:
        return bool(self.openrouter_api_key)

    @property
    def dense_retrieval_enabled(self) -> bool:
        return self.embeddings_enabled and bool(self.openrouter_api_key)

    @property
    def scrapingbee_enabled(self) -> bool:
        return bool(self.scrapingbee_api_key)

    def ensure_directories(self) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
        self.extracted_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
