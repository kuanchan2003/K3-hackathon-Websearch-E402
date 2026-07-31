from __future__ import annotations

import json
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest

from codebase.backend import ai_service


def _web_settings(*, kill_switch: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        openrouter_api_key="or-test-key",
        openrouter_model="openai/gpt-4o-mini",
        openrouter_base_url="https://openrouter.ai/api/v1",
        openrouter_site_url="http://localhost:8000",
        openrouter_app_name="VLearn Deep Dive Test",
        web_search_enabled=True,
        web_search_kill_switch=kill_switch,
        ai_enabled=True,
    )


def _web_response(
    url: str,
    *,
    web_search_requests: int | None = 1,
) -> httpx.Response:
    usage: dict[str, object] = {}
    if web_search_requests is not None:
        usage["server_tool_use"] = {
            "web_search_requests": web_search_requests,
        }
    request = httpx.Request("POST", url)
    return httpx.Response(
        200,
        request=request,
        json={
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "Nguồn chính thức có thông tin cập nhật.",
                        "annotations": [
                            {
                                "type": "url_citation",
                                "url_citation": {
                                    "url": "https://example.edu/research",
                                    "title": "Research update",
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": usage,
        },
    )


def test_sanitize_web_query_redacts_email_api_token_and_private_url():
    api_token = "sk-or-v1-" + ("a" * 64)
    email = "student.private@example.com"
    private_url = "http://192.168.10.25:8080/internal?secret=course"
    raw = (
        "Tìm tài liệu Transformer cho "
        f"{email}; token={api_token}; dashboard={private_url}"
    )

    sanitized = ai_service.sanitize_web_query(raw)

    assert "Transformer" in sanitized
    assert email not in sanitized
    assert api_token not in sanitized
    assert private_url not in sanitized
    assert "192.168.10.25" not in sanitized


@pytest.mark.parametrize(
    "unsafe_url",
    [
        "http://localhost:8000/admin",
        "http://127.0.0.1/internal",
        "http://10.20.30.40/private",
        "http://172.16.0.2/private",
        "http://192.168.1.20/private",
        "http://169.254.169.254/latest/meta-data",
        "https://user:password@example.edu/research",
        "javascript:alert(document.domain)",
        "data:text/html,<script>alert(1)</script>",
        "file:///etc/passwd",
    ],
)
def test_validate_web_citations_rejects_unsafe_targets(unsafe_url: str):
    citations = [
        {
            "source_type": "web",
            "url": unsafe_url,
            "title": "Untrusted result",
        }
    ]

    assert ai_service.validate_web_citations(citations) == []


def test_validate_web_citations_canonicalizes_tracking_fragment_and_deduplicates():
    citations = [
        {
            "source_type": "web",
            "url": (
                "https://Example.EDU/research/?utm_source=vlearn"
                "&utm_medium=chat&fbclid=tracking#results"
            ),
            "title": "Tracked result",
        },
        {
            "source_type": "web",
            "url": "https://example.edu/research",
            "title": "Canonical result",
        },
    ]

    validated = ai_service.validate_web_citations(citations)

    assert len(validated) == 1
    canonical_url = validated[0]["url"]
    parsed = urlsplit(canonical_url)
    query_keys = {key.lower() for key, _ in parse_qsl(parsed.query)}
    assert parsed.scheme == "https"
    assert parsed.hostname == "example.edu"
    assert parsed.fragment == ""
    assert not {
        "utm_source",
        "utm_medium",
        "fbclid",
    }.intersection(query_keys)


def test_generate_web_answer_enforces_privacy_and_single_search_contract(
    monkeypatch,
):
    captured: dict[str, object] = {}
    local_evidence_sentinel = "LOCAL_EVIDENCE_MUST_NEVER_LEAVE_VLEARN"

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return _web_response(url, web_search_requests=1)

    monkeypatch.setattr(ai_service, "settings", _web_settings())
    monkeypatch.setattr(ai_service.httpx, "post", fake_post)

    answer, citations, mode = ai_service.generate_web_answer(
        "Ứng dụng Transformer mới nhất là gì?",
        "Cần bổ sung ứng dụng mới và nguồn chính thức.",
        [
            {
                "source_type": "local_pdf",
                "document_id": "doc-private",
                "chunk_id": "chunk-private",
                "text": local_evidence_sentinel,
            }
        ],
    )

    payload = captured["json"]
    serialized_payload = json.dumps(payload, ensure_ascii=False)
    assert answer
    assert citations
    assert mode == "openrouter_web:openai/gpt-4o-mini"
    assert payload["provider"]["data_collection"] == "deny"
    assert payload["max_tool_calls"] == 1
    assert payload["tools"][0]["type"] == "openrouter:web_search"
    assert payload["tools"][0]["parameters"]["max_uses"] == 1
    assert local_evidence_sentinel not in serialized_payload


@pytest.mark.parametrize("web_search_requests", [None, 0, 2])
def test_generate_web_answer_requires_exactly_one_server_web_search(
    monkeypatch,
    web_search_requests: int | None,
):
    def fake_post(url, **kwargs):
        return _web_response(
            url,
            web_search_requests=web_search_requests,
        )

    monkeypatch.setattr(ai_service, "settings", _web_settings())
    monkeypatch.setattr(ai_service.httpx, "post", fake_post)

    with pytest.raises(RuntimeError, match="(?i)(web search|server tool)"):
        ai_service.generate_web_answer(
            "Nguồn cập nhật là gì?",
            "Cần nguồn chính thức.",
            [],
        )


def test_web_search_kill_switch_never_calls_provider(monkeypatch):
    provider_calls = 0

    def provider_must_not_run(*args, **kwargs):
        nonlocal provider_calls
        provider_calls += 1
        raise AssertionError("Provider must not be called while kill switch is on")

    monkeypatch.setattr(
        ai_service,
        "settings",
        _web_settings(kill_switch=True),
    )
    monkeypatch.setattr(ai_service.httpx, "post", provider_must_not_run)

    with pytest.raises(RuntimeError):
        ai_service.generate_web_answer(
            "Nguồn mới nhất là gì?",
            "Cần thông tin mới.",
            [],
        )

    assert provider_calls == 0


def test_http_429_raises_sanitized_rate_limit_error(monkeypatch):
    provider_secret = "provider-debug-secret-must-not-leak"

    def fake_post(url, **kwargs):
        request = httpx.Request("POST", url)
        return httpx.Response(
            429,
            request=request,
            headers={"Retry-After": "17"},
            text=f"rate limited; internal={provider_secret}",
        )

    monkeypatch.setattr(ai_service, "settings", _web_settings())
    monkeypatch.setattr(ai_service.httpx, "post", fake_post)

    with pytest.raises(ai_service.OpenRouterError) as caught:
        ai_service.generate_web_answer(
            "Nguồn cập nhật là gì?",
            "Cần nguồn chính thức.",
            [],
        )

    assert caught.value.code == "WEB_RATE_LIMITED"
    assert provider_secret not in str(caught.value)
    assert provider_secret not in repr(caught.value)
