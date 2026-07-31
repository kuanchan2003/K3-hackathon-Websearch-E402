from __future__ import annotations

from typing import Any, Literal

from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, Field, model_validator


class TutorQuery(BaseModel):
    session_id: str = Field(min_length=1, max_length=120)
    course_id: str = Field(min_length=1, max_length=120)
    module_id: str | None = Field(default=None, max_length=120)
    lesson_id: str | None = Field(default=None, max_length=120)
    document_id: str | None = Field(default=None, max_length=120)
    page_number: int | None = Field(default=None, ge=1)
    selected_text: str | None = Field(default=None, max_length=5000)
    message: str = Field(min_length=1, max_length=5000)
    web_search: bool = False
    use_crawled_content: bool = True


class ConsentDecision(BaseModel):
    request_id: str = Field(min_length=1, max_length=120)
    decision: Literal["granted", "denied"]


class Citation(BaseModel):
    source_type: Literal["local_pdf", "web_crawl", "web"]
    evidence_id: str | None = None
    document_id: str | None = None
    source_id: str | None = None
    chunk_id: str | None = None
    file_name: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    url: str | None = None
    title: str | None = None
    published_at: str | None = None
    crawled_at: str | None = None
    authority_score: float | None = Field(default=None, ge=0.0, le=1.0)
    relationship: Literal[
        "supports",
        "extends",
        "updates",
        "contradicts",
        "unrelated",
    ] | None = None
    accessed_at: str | None = None
    content_provider: str | None = None
    fetch_status: str | None = None

    @model_validator(mode="after")
    def validate_source_fields(self) -> "Citation":
        if self.source_type == "local_pdf":
            if not all(
                (
                    self.document_id,
                    self.evidence_id,
                    self.chunk_id,
                    self.file_name,
                    self.page_start,
                    self.page_end,
                )
            ):
                raise ValueError("Citation PDF thiếu file, chunk hoặc số trang.")
        elif self.source_type == "web_crawl":
            if not all(
                (
                    self.evidence_id,
                    self.source_id,
                    self.chunk_id,
                    self.url,
                    self.title,
                    self.crawled_at,
                )
            ):
                raise ValueError("Citation web crawl thiếu source/chunk/URL/thời gian.")
        elif not self.url:
            raise ValueError("Citation live web phải có URL.")
        return self


class CrawledSourceInput(BaseModel):
    url: AnyHttpUrl
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=20, max_length=500_000)
    crawled_at: datetime | None = None
    published_at: datetime | None = None
    language: str | None = Field(default=None, max_length=20)
    authority_score: float = Field(default=0.7, ge=0.0, le=1.0)


class QueryResponse(BaseModel):
    request_id: str
    status: str
    scope_status: str
    answer_mode: str | None = None
    answer: str | None = None
    local_answer: str | None = None
    missing_information: list[str] = Field(default_factory=list)
    consent_message: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    local_confidence: float | None = None
    retrieval: dict[str, Any] | None = None
    crawled_retrieval: dict[str, Any] | None = None
    web_search_plan: dict[str, Any] | None = None
    trace: list[dict[str, Any]] = Field(default_factory=list)
    message: str | None = None
    affected_pages: list[int] = Field(default_factory=list)
    ai_mode: str = "deterministic"
