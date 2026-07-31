from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest

from codebase.backend import scrapingbee_service


API_KEY = "sb-test-secret-key"
RAW_PROVIDER_BODY = "provider-debug-body-that-must-not-leak"


def _settings(**overrides: object) -> SimpleNamespace:
    values: dict[str, object] = {
        "scrapingbee_api_key": API_KEY,
        "scrapingbee_base_url": "https://app.scrapingbee.com/api/v1",
        "scrapingbee_render_js": False,
        "scrapingbee_dns_validation": False,
        "scrapingbee_require_resolved_url": True,
        "scrapingbee_block_resources": True,
        "scrapingbee_timeout_ms": 7_000,
        "scrapingbee_timeout_seconds": 7,
        "scrapingbee_request_timeout_seconds": 7,
        "scrapingbee_max_content_chars": 24,
        "scrapingbee_max_response_chars": 24,
        "crawled_content_max_chars": 24,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _response(
    status_code: int = 200,
    *,
    content: str = "0123456789abcdefghijklmnopqrstuv",
    resolved_url: str | None = "https://docs.example.edu/final",
    cost: str | None = "6",
    target_content_type: str | None = "text/html; charset=utf-8",
    output_content_type: str | None = "text/markdown; charset=utf-8",
) -> httpx.Response:
    headers: dict[str, str] = {}
    if output_content_type is not None:
        headers["content-type"] = output_content_type
    if target_content_type is not None:
        headers["Spb-content-type"] = target_content_type
    if resolved_url is not None:
        headers["Spb-resolved-url"] = resolved_url
    if cost is not None:
        headers["Spb-cost"] = cost
    request = httpx.Request(
        "GET",
        "https://app.scrapingbee.com/api/v1",
    )
    body: dict[str, object]
    if output_content_type is None:
        body = {"content": content.encode("utf-8")}
    else:
        body = {"text": content}
    return httpx.Response(
        status_code,
        request=request,
        headers=headers,
        **body,
    )


def _assert_safe_error(
    error: scrapingbee_service.ScrapingBeeError,
    *,
    code_fragment: str,
    status_code: int | None,
    retryable: bool,
) -> None:
    assert error.code.startswith("SCRAPINGBEE_")
    assert code_fragment in error.code
    assert error.status_code == status_code
    assert error.retryable is retryable
    assert error.safe_message
    assert str(error) == error.safe_message
    combined = f"{error.code} {error.safe_message} {error}"
    assert API_KEY not in combined
    assert RAW_PROVIDER_BODY not in combined


def test_fetch_page_sends_bearer_contract_and_parses_capped_result(monkeypatch):
    captured: dict[str, object] = {}

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        captured["url"] = url
        captured.update(kwargs)
        return _response()

    monkeypatch.setattr(scrapingbee_service, "settings", _settings())
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    page = scrapingbee_service.fetch_page(
        "https://docs.example.edu/start",
        tag="course-ai",
    )

    assert isinstance(page, scrapingbee_service.ScrapedPage)
    assert page.url == "https://docs.example.edu/final"
    assert page.content == "0123456789abcdefghijklmn"
    assert len(page.content) == 24
    assert page.content_type == "text/html"
    assert page.status_code == 200
    assert page.credits == 6
    assert page.fetched_at.tzinfo is not None

    assert captured["url"] == "https://app.scrapingbee.com/api/v1"
    headers = captured["headers"]
    params = captured["params"]
    assert isinstance(headers, dict)
    assert isinstance(params, dict)
    assert headers["Authorization"] == f"Bearer {API_KEY}"
    assert API_KEY not in str(captured["url"])
    assert API_KEY not in str(params)
    assert params["url"] == "https://docs.example.edu/start"
    assert params["return_page_markdown"] == "true"
    assert params["render_js"] == "false"
    assert params["block_resources"] == "true"
    assert params["block_ads"] == "true"
    assert params["transparent_status_code"] == "true"
    assert params["timeout"] == 7_000
    assert params["tag"] == "course-ai"
    assert isinstance(captured["timeout"], (int, float))
    assert 0 < captured["timeout"] <= 10


def test_fetch_page_render_js_is_configurable_and_omits_empty_tag(monkeypatch):
    captured: dict[str, object] = {}

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        captured.update(kwargs)
        return _response(content="# Markdown", cost=None)

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(scrapingbee_render_js=True),
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    page = scrapingbee_service.fetch_page("https://docs.example.edu/start")

    params = captured["params"]
    assert isinstance(params, dict)
    assert params["render_js"] == "true"
    assert params["block_resources"] == "true"
    assert "tag" not in params
    assert page.url == "https://docs.example.edu/final"
    assert page.credits is None


@pytest.mark.parametrize(
    "unsafe_url",
    [
        "http://docs.example.edu/page",
        "https://localhost/admin",
        "https://127.0.0.1/internal",
        "https://10.10.0.8/private",
        "https://172.16.0.8/private",
        "https://192.168.1.8/private",
        "https://169.254.169.254/latest/meta-data",
        "https://[::1]/internal",
        "https://user:password@docs.example.edu/page",
        "file:///etc/passwd",
        "javascript:alert(1)",
    ],
)
def test_fetch_page_rejects_unsafe_input_without_contacting_provider(
    monkeypatch,
    unsafe_url: str,
):
    outbound_calls = 0

    def forbidden_get(*args: object, **kwargs: object) -> httpx.Response:
        nonlocal outbound_calls
        outbound_calls += 1
        raise AssertionError("Unsafe URLs must be rejected before network access")

    monkeypatch.setattr(scrapingbee_service, "settings", _settings())
    monkeypatch.setattr(scrapingbee_service.httpx, "get", forbidden_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page(unsafe_url)

    assert outbound_calls == 0
    _assert_safe_error(
        caught.value,
        code_fragment="UNSAFE",
        status_code=None,
        retryable=False,
    )


@pytest.mark.parametrize(
    "resolved_url",
    [
        "http://docs.example.edu/page",
        "https://localhost/admin",
        "https://127.0.0.1/internal",
        "https://10.0.0.9/private",
        "https://172.31.255.9/private",
        "https://192.168.0.9/private",
        "https://169.254.169.254/latest/meta-data",
        "https://[::1]/internal",
        "https://user:password@docs.example.edu/page",
    ],
)
def test_fetch_page_rejects_unsafe_provider_resolved_url(
    monkeypatch,
    resolved_url: str,
):
    outbound_calls = 0

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        nonlocal outbound_calls
        outbound_calls += 1
        return _response(
            content=f"{RAW_PROVIDER_BODY} {API_KEY}",
            resolved_url=resolved_url,
        )

    monkeypatch.setattr(scrapingbee_service, "settings", _settings())
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert outbound_calls == 1
    _assert_safe_error(
        caught.value,
        code_fragment="UNSAFE",
        status_code=None,
        retryable=False,
    )
    assert caught.value.provider_called is True
    assert caught.value.provider_status_code == 200
    assert caught.value.credits == 6


def test_fetch_page_missing_api_key_never_contacts_provider(monkeypatch):
    outbound_calls = 0

    def forbidden_get(*args: object, **kwargs: object) -> httpx.Response:
        nonlocal outbound_calls
        outbound_calls += 1
        raise AssertionError("Missing configuration must fail before network access")

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(scrapingbee_api_key=None),
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", forbidden_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert outbound_calls == 0
    _assert_safe_error(
        caught.value,
        code_fragment="CONFIG",
        status_code=None,
        retryable=False,
    )


@pytest.mark.parametrize(
    ("status_code", "code_fragment", "retryable"),
    [
        (401, "AUTH", False),
        (429, "RATE", True),
        (500, "UPSTREAM", True),
        (503, "UPSTREAM", True),
    ],
)
def test_fetch_page_maps_provider_status_to_safe_structured_error(
    monkeypatch,
    status_code: int,
    code_fragment: str,
    retryable: bool,
):
    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        return _response(
            status_code,
            content=f"{RAW_PROVIDER_BODY}; api_key={API_KEY}",
        )

    monkeypatch.setattr(scrapingbee_service, "settings", _settings())
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    _assert_safe_error(
        caught.value,
        code_fragment=code_fragment,
        status_code=status_code,
        retryable=retryable,
    )
    assert caught.value.provider_called is True
    assert caught.value.provider_status_code == status_code
    assert caught.value.credits == 6


def test_fetch_page_maps_timeout_without_leaking_exception_or_key(monkeypatch):
    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        request = httpx.Request("GET", url)
        raise httpx.ReadTimeout(
            f"{RAW_PROVIDER_BODY}; Authorization: Bearer {API_KEY}",
            request=request,
        )

    monkeypatch.setattr(scrapingbee_service, "settings", _settings())
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    _assert_safe_error(
        caught.value,
        code_fragment="TIMEOUT",
        status_code=None,
        retryable=True,
    )
    assert caught.value.provider_called is True
    assert caught.value.provider_status_code is None
    assert caught.value.credits is None
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_fetch_page_dns_validates_requested_and_final_hostnames(monkeypatch):
    resolved_hosts: list[str] = []

    def fake_resolver(hostname: str) -> tuple[str, ...]:
        resolved_hosts.append(hostname)
        return ("8.8.8.8", "2001:4860:4860::8888")

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        return _response(resolved_url="https://cdn.example.edu/final")

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(scrapingbee_dns_validation=True),
    )
    monkeypatch.setattr(
        scrapingbee_service,
        "_resolve_public_addresses",
        fake_resolver,
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    page = scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert page.url == "https://cdn.example.edu/final"
    assert resolved_hosts == ["docs.example.edu", "cdn.example.edu"]


def test_fetch_page_rejects_mixed_private_dns_before_provider(monkeypatch):
    outbound_calls = 0

    def mixed_resolver(hostname: str) -> tuple[str, ...]:
        return ("8.8.8.8", "10.0.0.8")

    def forbidden_get(*args: object, **kwargs: object) -> httpx.Response:
        nonlocal outbound_calls
        outbound_calls += 1
        raise AssertionError("Mixed/private DNS must fail before provider access")

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(scrapingbee_dns_validation=True),
    )
    monkeypatch.setattr(
        scrapingbee_service,
        "_resolve_public_addresses",
        mixed_resolver,
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", forbidden_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert outbound_calls == 0
    assert "UNSAFE" in caught.value.code
    assert caught.value.provider_called is False
    assert caught.value.provider_status_code is None
    assert caught.value.credits is None


def test_fetch_page_rejects_private_final_dns_and_keeps_cost(monkeypatch):
    outbound_calls = 0

    def split_resolver(hostname: str) -> tuple[str, ...]:
        if hostname == "docs.example.edu":
            return ("8.8.8.8",)
        return ("192.168.10.9",)

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        nonlocal outbound_calls
        outbound_calls += 1
        return _response(
            resolved_url="https://redirect.example.edu/private",
            cost="9",
        )

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(scrapingbee_dns_validation=True),
    )
    monkeypatch.setattr(
        scrapingbee_service,
        "_resolve_public_addresses",
        split_resolver,
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert outbound_calls == 1
    assert "UNSAFE" in caught.value.code
    assert caught.value.provider_called is True
    assert caught.value.provider_status_code == 200
    assert caught.value.credits == 9


def test_missing_api_key_does_not_resolve_dns(monkeypatch):
    dns_calls = 0

    def forbidden_resolver(hostname: str) -> tuple[str, ...]:
        nonlocal dns_calls
        dns_calls += 1
        raise AssertionError("Missing provider configuration must precede DNS")

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(
            scrapingbee_api_key=None,
            scrapingbee_dns_validation=True,
        ),
    )
    monkeypatch.setattr(
        scrapingbee_service,
        "_resolve_public_addresses",
        forbidden_resolver,
    )

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert "CONFIG" in caught.value.code
    assert caught.value.provider_called is False
    assert dns_calls == 0


@pytest.mark.parametrize(
    ("dns_validation", "require_resolved_url"),
    [
        (False, True),
        (False, False),
        (True, False),
    ],
)
def test_fetch_page_missing_final_url_fails_closed_with_cost(
    monkeypatch,
    dns_validation: bool,
    require_resolved_url: bool,
):
    def public_resolver(hostname: str) -> tuple[str, ...]:
        return ("8.8.8.8",)

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        return _response(resolved_url=None, cost="7")

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(
            scrapingbee_dns_validation=dns_validation,
            scrapingbee_require_resolved_url=require_resolved_url,
        ),
    )
    monkeypatch.setattr(
        scrapingbee_service,
        "_resolve_public_addresses",
        public_resolver,
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert caught.value.code == "SCRAPINGBEE_MISSING_RESOLVED_URL"
    assert caught.value.status_code == 200
    assert caught.value.provider_called is True
    assert caught.value.provider_status_code == 200
    assert caught.value.credits == 7


@pytest.mark.parametrize(
    ("target_content_type", "output_content_type", "code_fragment"),
    [
        (None, "text/markdown; charset=utf-8", "MISSING_CONTENT_TYPE"),
        ("text/html", None, "MISSING_CONTENT_TYPE"),
        ("application/pdf", "text/markdown", "UNSUPPORTED_CONTENT_TYPE"),
        ("text/html", "application/octet-stream", "UNSUPPORTED_CONTENT_TYPE"),
    ],
)
def test_fetch_page_rejects_unverified_or_binary_content_type_with_cost(
    monkeypatch,
    target_content_type: str | None,
    output_content_type: str | None,
    code_fragment: str,
):
    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        return _response(
            target_content_type=target_content_type,
            output_content_type=output_content_type,
            cost="11",
        )

    monkeypatch.setattr(scrapingbee_service, "settings", _settings())
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert code_fragment in caught.value.code
    assert caught.value.provider_called is True
    assert caught.value.provider_status_code == 200
    assert caught.value.credits == 11


def test_fetch_page_uses_spb_target_content_type(monkeypatch):
    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        return _response(
            content="plain target converted to markdown",
            target_content_type="text/plain; charset=utf-8",
            output_content_type="text/markdown; charset=utf-8",
        )

    monkeypatch.setattr(scrapingbee_service, "settings", _settings())
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    page = scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert page.content_type == "text/plain"
    assert page.resolved_url_verified is True


def test_fetch_page_accepts_live_markdown_response_mislabeled_as_json(
    monkeypatch,
):
    markdown = "[Skip to content](#skip)\n\n# Official model page"

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        return _response(
            content=markdown,
            target_content_type="text/html; charset=utf-8",
            output_content_type="application/json; charset=utf-8",
        )

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(scrapingbee_max_content_chars=2_000),
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    page = scrapingbee_service.fetch_page(
        "https://docs.example.edu/start"
    )

    assert page.content == markdown
    assert page.content_type == "text/html"
    assert page.response_bytes == len(markdown.encode("utf-8"))


@pytest.mark.parametrize(
    "json_body",
    [
        '{"body": "# not trusted as Markdown"}',
        '["# not trusted as Markdown"]',
        '"# not trusted as Markdown"',
    ],
)
def test_fetch_page_rejects_real_json_from_markdown_transport(
    monkeypatch,
    json_body: str,
):
    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        return _response(
            content=json_body,
            target_content_type="text/html",
            output_content_type="application/json; charset=utf-8",
            cost="17",
        )

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(scrapingbee_max_content_chars=2_000),
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page(
            "https://docs.example.edu/start"
        )

    assert caught.value.code == "SCRAPINGBEE_UNEXPECTED_JSON_BODY"
    assert caught.value.provider_called is True
    assert caught.value.provider_status_code == 200
    assert caught.value.credits == 17


@pytest.mark.parametrize(
    ("body", "max_chars", "code_fragment"),
    [
        (b"123456789", 2, "CONTENT_TOO_LARGE"),
        (b"text\x00binary", 24, "BINARY_CONTENT"),
        (b"\xff\xfe", 24, "INVALID_ENCODING"),
        (b" \r\n\t ", 24, "EMPTY_CONTENT"),
    ],
)
def test_post_response_content_errors_keep_provider_cost(
    monkeypatch,
    body: bytes,
    max_chars: int,
    code_fragment: str,
):
    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        return httpx.Response(
            200,
            request=httpx.Request(
                "GET",
                "https://app.scrapingbee.com/api/v1",
            ),
            headers={
                "Content-Type": "text/markdown; charset=utf-8",
                "Spb-content-type": "text/html; charset=utf-8",
                "Spb-resolved-url": "https://docs.example.edu/final",
                "Spb-cost": "13",
            },
            content=body,
        )

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(scrapingbee_max_content_chars=max_chars),
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert code_fragment in caught.value.code
    assert caught.value.provider_called is True
    assert caught.value.provider_status_code == 200
    assert caught.value.credits == 13


@pytest.mark.parametrize(
    "unsafe_base_url",
    [
        "http://app.scrapingbee.com/api/v1",
        "https://evil.example/api/v1",
        "https://app.scrapingbee.com.evil.example/api/v1",
        "https://user:password@app.scrapingbee.com/api/v1",
        "https://127.0.0.1/api/v1",
        "https://app.scrapingbee.com:444/api/v1",
        f"https://{API_KEY}@app.scrapingbee.com:notaport/api/v1",
        "https://app.scrapingbee.com/api/v2",
        "https://app.scrapingbee.com/api/v1?next=https://evil.example",
        "https://app.scrapingbee.com/api/v1#fragment",
    ],
)
def test_fetch_page_rejects_untrusted_base_url_before_key_is_sent(
    monkeypatch,
    unsafe_base_url: str,
):
    outbound_calls = 0
    dns_calls = 0

    def forbidden_get(*args: object, **kwargs: object) -> httpx.Response:
        nonlocal outbound_calls
        outbound_calls += 1
        raise AssertionError("API key must only be sent to the official origin")

    def forbidden_resolver(hostname: str) -> tuple[str, ...]:
        nonlocal dns_calls
        dns_calls += 1
        raise AssertionError("Invalid provider config must precede target DNS")

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(
            scrapingbee_base_url=unsafe_base_url,
            scrapingbee_dns_validation=True,
        ),
    )
    monkeypatch.setattr(
        scrapingbee_service,
        "_resolve_public_addresses",
        forbidden_resolver,
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", forbidden_get)

    with pytest.raises(scrapingbee_service.ScrapingBeeError) as caught:
        scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert caught.value.code == "SCRAPINGBEE_UNSAFE_BASE_URL"
    assert caught.value.provider_called is False
    assert caught.value.provider_status_code is None
    assert caught.value.credits is None
    assert outbound_calls == 0
    assert dns_calls == 0
    assert API_KEY not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_fetch_page_canonicalizes_official_base_url(monkeypatch):
    captured_urls: list[str] = []

    def fake_get(url: str, **kwargs: object) -> httpx.Response:
        captured_urls.append(url)
        return _response(content="verified content")

    monkeypatch.setattr(
        scrapingbee_service,
        "settings",
        _settings(
            scrapingbee_base_url=(
                "https://app.scrapingbee.com:443/api/v1/"
            )
        ),
    )
    monkeypatch.setattr(scrapingbee_service.httpx, "get", fake_get)

    scrapingbee_service.fetch_page("https://docs.example.edu/start")

    assert captured_urls == ["https://app.scrapingbee.com/api/v1"]
