from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx

from .config import settings


DEFAULT_BASE_URL = "https://app.scrapingbee.com/api/v1"
DEFAULT_TIMEOUT_MS = 15_000
DEFAULT_MAX_CONTENT_CHARS = 20_000
ALLOWED_CONTENT_TYPES = frozenset(
    {
        "text/html",
        "text/markdown",
        "text/plain",
    }
)
# ScrapingBee's ``return_page_markdown=true`` endpoint currently labels some
# plain Markdown responses as ``application/json`` even though the body is not
# JSON. Keep the target-page allowlist strict, and accept this provider output
# type only because this function always requests the Markdown conversion.
ALLOWED_MARKDOWN_OUTPUT_CONTENT_TYPES = ALLOWED_CONTENT_TYPES | frozenset(
    {"application/json"}
)
_HOST_LABEL_RE = re.compile(r"^[a-z0-9-]+$")


class ScrapingBeeError(RuntimeError):
    """A provider error whose message is safe to return to an API client."""

    def __init__(
        self,
        code: str,
        safe_message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        provider_called: bool = False,
        credits: int | None = None,
        provider_status_code: int | None = None,
    ) -> None:
        super().__init__(safe_message)
        self.code = code
        self.safe_message = safe_message
        self.status_code = status_code
        self.retryable = retryable
        self.provider_called = provider_called
        self.credits = credits
        self.provider_status_code = provider_status_code


@dataclass(frozen=True)
class ScrapedPage:
    url: str
    content: str
    content_type: str
    status_code: int
    credits: int | None
    fetched_at: datetime
    response_bytes: int = 0
    full_content_hash: str | None = None
    initial_status_code: int | None = None
    resolved_url_verified: bool = True


def _unsafe_url(message: str = "URL cần thu thập không an toàn.") -> ScrapingBeeError:
    return ScrapingBeeError("SCRAPINGBEE_UNSAFE_URL", message)


def _is_public_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return not (
        address.is_private
        or address.is_reserved
        or address.is_link_local
        or address.is_loopback
        or address.is_multicast
        or address.is_unspecified
    )


def _normalized_hostname(hostname: str) -> str:
    candidate = hostname.strip().rstrip(".").lower()
    if not candidate:
        raise _unsafe_url()
    try:
        ascii_hostname = candidate.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise _unsafe_url() from exc
    if len(ascii_hostname) > 253:
        raise _unsafe_url()
    labels = ascii_hostname.split(".")
    if any(
        not label
        or len(label) > 63
        or not _HOST_LABEL_RE.fullmatch(label)
        or label.startswith("-")
        or label.endswith("-")
        for label in labels
    ):
        raise _unsafe_url()
    return ascii_hostname


def validate_resolved_url(
    url: str,
    *,
    resolver: Callable[[str], Iterable[str]] | None = None,
) -> str:
    """Validate a ScrapingBee final URL and return its stripped representation.

    ``resolver`` is optional so callers with a trusted DNS resolver can also
    reject public hostnames that resolve to non-public addresses. Fetching
    always validates IP literals and unsafe host suffixes without DNS I/O.
    """

    if not isinstance(url, str):
        raise _unsafe_url()
    candidate = url.strip()
    if not candidate or any(ord(char) < 32 for char in candidate):
        raise _unsafe_url()
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
        username = parsed.username
        password = parsed.password
        hostname = parsed.hostname
    except ValueError as exc:
        raise _unsafe_url() from exc
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise _unsafe_url()
    if username is not None or password is not None or "@" in parsed.netloc:
        raise _unsafe_url("URL chứa thông tin đăng nhập và đã bị từ chối.")
    if "\\" in parsed.netloc:
        raise _unsafe_url()
    if port not in (None, 443):
        raise _unsafe_url("URL phải sử dụng cổng HTTPS tiêu chuẩn 443.")
    if hostname is None:
        raise _unsafe_url()

    host = hostname.strip().rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        raise _unsafe_url()
    if host in {"local", "internal"} or host.endswith((".local", ".internal")):
        raise _unsafe_url()

    try:
        literal_address = ipaddress.ip_address(host)
    except ValueError:
        literal_address = None
    if literal_address is not None:
        if not _is_public_ip(host):
            raise _unsafe_url()
        normalized_host = host
    else:
        normalized_host = _normalized_hostname(host)
        # Alternative all-numeric host notations can resolve to a loopback or
        # private IPv4 address even though ipaddress does not parse them.
        if normalized_host.replace(".", "").isdigit():
            raise _unsafe_url()

    if resolver is not None:
        try:
            resolved_addresses = tuple(resolver(normalized_host))
        except Exception as exc:
            raise ScrapingBeeError(
                "SCRAPINGBEE_URL_RESOLUTION_FAILED",
                "Không thể xác minh địa chỉ mạng của nguồn web.",
                retryable=True,
            ) from exc
        if not resolved_addresses or any(
            not _is_public_ip(str(address)) for address in resolved_addresses
        ):
            raise _unsafe_url()
    return candidate


def is_safe_public_https_url(
    url: str,
    *,
    resolver: Callable[[str], Iterable[str]] | None = None,
) -> bool:
    """Boolean form of :func:`validate_resolved_url` for policy callbacks."""

    try:
        validate_resolved_url(url, resolver=resolver)
    except ScrapingBeeError:
        return False
    return True


def _resolve_public_addresses(hostname: str) -> tuple[str, ...]:
    try:
        records = socket.getaddrinfo(
            hostname,
            443,
            type=socket.SOCK_STREAM,
        )
    except OSError as exc:
        raise ScrapingBeeError(
            "SCRAPINGBEE_URL_RESOLUTION_FAILED",
            "Không thể xác minh địa chỉ mạng của nguồn web.",
            retryable=True,
        ) from exc
    return tuple(
        dict.fromkeys(
            str(record[4][0])
            for record in records
            if record[4] and record[4][0]
        )
    )


def _setting_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(getattr(settings, name, default))
    except (TypeError, ValueError):
        value = default
    return min(max(value, minimum), maximum)


def _validated_base_url(value: object) -> str:
    candidate = str(value).strip() if value else DEFAULT_BASE_URL
    parsed = None
    port: int | None = None
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError:
        pass
    if (
        parsed is None
        or parsed.scheme.lower() != "https"
        or parsed.hostname != "app.scrapingbee.com"
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parsed.path not in {"/api/v1", "/api/v1/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ScrapingBeeError(
            "SCRAPINGBEE_UNSAFE_BASE_URL",
            "Endpoint ScrapingBee không hợp lệ.",
        )
    # Canonicalizing prevents subtle URL spelling differences from affecting
    # which origin receives the Authorization header.
    return DEFAULT_BASE_URL


def _header_value(headers: Mapping[str, Any], name: str) -> str | None:
    direct = headers.get(name)
    if direct is not None:
        return str(direct).strip()
    lowered_name = name.lower()
    for key, value in headers.items():
        if str(key).lower() == lowered_name:
            return str(value).strip()
    return None


def _parse_credits(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        credits = int(value)
    except (TypeError, ValueError):
        return None
    return credits if credits >= 0 else None


def _parse_status_code(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        status_code = int(value)
    except (TypeError, ValueError):
        return None
    return status_code if 100 <= status_code <= 599 else None


def _attach_provider_attempt(
    error: ScrapingBeeError,
    *,
    status_code: int | None,
    credits: int | None,
) -> ScrapingBeeError:
    error.provider_called = True
    error.credits = credits
    error.provider_status_code = status_code
    return error


def _raise_for_status(status_code: int) -> None:
    if 200 <= status_code < 300:
        return
    if status_code == 401:
        raise ScrapingBeeError(
            "SCRAPINGBEE_AUTH_OR_QUOTA",
            "ScrapingBee từ chối xác thực hoặc tài khoản đã hết credits.",
            status_code=status_code,
        )
    if status_code == 429:
        raise ScrapingBeeError(
            "SCRAPINGBEE_RATE_LIMITED",
            "ScrapingBee đang giới hạn số yêu cầu đồng thời; vui lòng thử lại sau.",
            status_code=status_code,
            retryable=True,
        )
    if status_code >= 500:
        raise ScrapingBeeError(
            "SCRAPINGBEE_UPSTREAM_UNAVAILABLE",
            "Dịch vụ thu thập web tạm thời không khả dụng.",
            status_code=status_code,
            retryable=True,
        )
    if status_code in {408, 425}:
        raise ScrapingBeeError(
            "SCRAPINGBEE_TARGET_TEMPORARY_FAILURE",
            "Trang web đích chưa thể phản hồi; vui lòng thử lại sau.",
            status_code=status_code,
            retryable=True,
        )
    if status_code in {404, 410}:
        raise ScrapingBeeError(
            "SCRAPINGBEE_TARGET_NOT_FOUND",
            "Trang web đích không tồn tại hoặc không còn khả dụng.",
            status_code=status_code,
        )
    if status_code == 413:
        raise ScrapingBeeError(
            "SCRAPINGBEE_CONTENT_TOO_LARGE",
            "Nội dung trang web vượt quá giới hạn cho phép.",
            status_code=status_code,
        )
    raise ScrapingBeeError(
        "SCRAPINGBEE_REQUEST_REJECTED",
        "Không thể thu thập trang web đích.",
        status_code=status_code,
    )


def fetch_page(url: str, *, tag: str | None = None) -> ScrapedPage:
    """Fetch one public HTTPS page as Markdown through ScrapingBee.

    The function deliberately performs one provider request and never retries:
    a caller can therefore enforce an exact credit budget per search run.
    """

    # Validate URL syntax and IP literals first, but do not leak the hostname
    # through DNS until the provider is known to be configured.
    requested_url = validate_resolved_url(url)
    api_key_value = getattr(settings, "scrapingbee_api_key", None)
    api_key = str(api_key_value).strip() if api_key_value else ""
    if not api_key:
        raise ScrapingBeeError(
            "SCRAPINGBEE_NOT_CONFIGURED",
            "ScrapingBee chưa được cấu hình.",
        )
    base_url = _validated_base_url(
        getattr(settings, "scrapingbee_base_url", DEFAULT_BASE_URL)
    )
    dns_validation = bool(
        getattr(settings, "scrapingbee_dns_validation", True)
    )
    resolver = _resolve_public_addresses if dns_validation else None
    if resolver is not None:
        requested_url = validate_resolved_url(
            requested_url,
            resolver=resolver,
        )

    timeout_ms = _setting_int(
        "scrapingbee_timeout_ms",
        DEFAULT_TIMEOUT_MS,
        1_000,
        140_000,
    )
    max_content_chars = _setting_int(
        "scrapingbee_max_content_chars",
        DEFAULT_MAX_CONTENT_CHARS,
        1,
        1_000_000,
    )
    render_js = bool(getattr(settings, "scrapingbee_render_js", False))
    params: dict[str, str | int] = {
        "url": requested_url,
        "return_page_markdown": "true",
        "render_js": "true" if render_js else "false",
        "block_resources": "true",
        "block_ads": "true",
        "transparent_status_code": "true",
        "timeout": timeout_ms,
    }
    if tag is not None and str(tag).strip():
        params["tag"] = str(tag).strip()

    response: httpx.Response | None = None
    provider_error: ScrapingBeeError | None = None
    try:
        response = httpx.get(
            base_url,
            params=params,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=(timeout_ms / 1_000) + 2.0,
        )
    except httpx.TimeoutException:
        provider_error = ScrapingBeeError(
            "SCRAPINGBEE_TIMEOUT",
            "Dịch vụ thu thập web đã hết thời gian chờ.",
            retryable=True,
            provider_called=True,
        )
    except httpx.RequestError:
        provider_error = ScrapingBeeError(
            "SCRAPINGBEE_NETWORK_ERROR",
            "Không thể kết nối tới dịch vụ thu thập web.",
            retryable=True,
            provider_called=True,
        )
    if provider_error is not None:
        # Raise outside the provider exception handler so a traceback cannot
        # retain an upstream exception message containing headers or secrets.
        raise provider_error
    if response is None:  # pragma: no cover - defensive type/runtime guard
        raise ScrapingBeeError(
            "SCRAPINGBEE_NETWORK_ERROR",
            "Không thể kết nối tới dịch vụ thu thập web.",
            retryable=True,
            provider_called=True,
        )

    status_code = int(response.status_code)
    headers = response.headers
    credits = _parse_credits(_header_value(headers, "Spb-cost"))
    initial_status_code = _parse_status_code(
        _header_value(headers, "Spb-initial-status-code")
    )
    try:
        _raise_for_status(status_code)
    except ScrapingBeeError as exc:
        _attach_provider_attempt(
            exc,
            status_code=status_code,
            credits=credits,
        )
        raise

    resolved_header = _header_value(headers, "Spb-resolved-url")
    # Never trust the requested URL as a substitute for the provider-observed
    # final URL: redirects are precisely where the destination can change.
    if not resolved_header:
        raise ScrapingBeeError(
            "SCRAPINGBEE_MISSING_RESOLVED_URL",
            "ScrapingBee không trả về URL đích để kiểm chứng.",
            status_code=status_code,
            provider_called=True,
            credits=credits,
            provider_status_code=status_code,
        )
    try:
        resolved_url = validate_resolved_url(
            resolved_header,
            resolver=resolver,
        )
    except ScrapingBeeError as exc:
        _attach_provider_attempt(
            exc,
            status_code=status_code,
            credits=credits,
        )
        raise

    raw_target_content_type = _header_value(headers, "Spb-content-type")
    raw_output_content_type = _header_value(headers, "Content-Type")
    if not raw_target_content_type or not raw_output_content_type:
        raise ScrapingBeeError(
            "SCRAPINGBEE_MISSING_CONTENT_TYPE",
            "ScrapingBee không trả về đủ loại nội dung để kiểm chứng.",
            status_code=status_code,
            provider_called=True,
            credits=credits,
            provider_status_code=status_code,
        )
    target_content_type = (
        raw_target_content_type.split(";", 1)[0].strip().lower()
    )
    output_content_type = (
        raw_output_content_type.split(";", 1)[0].strip().lower()
    )
    if (
        target_content_type not in ALLOWED_CONTENT_TYPES
        or output_content_type not in ALLOWED_MARKDOWN_OUTPUT_CONTENT_TYPES
    ):
        raise ScrapingBeeError(
            "SCRAPINGBEE_UNSUPPORTED_CONTENT_TYPE",
            "Trang web không trả về nội dung HTML, Markdown hoặc văn bản.",
            status_code=status_code,
            provider_called=True,
            credits=credits,
            provider_status_code=status_code,
        )

    raw_body = bytes(response.content)
    # A UTF-8 code point uses at most four bytes. This hard byte ceiling keeps
    # unexpectedly large provider responses out of the downstream RAG path.
    if len(raw_body) > max_content_chars * 4:
        raise ScrapingBeeError(
            "SCRAPINGBEE_CONTENT_TOO_LARGE",
            "Nội dung trang web vượt quá giới hạn cho phép.",
            status_code=status_code,
            provider_called=True,
            credits=credits,
            provider_status_code=status_code,
        )
    if b"\x00" in raw_body:
        raise ScrapingBeeError(
            "SCRAPINGBEE_BINARY_CONTENT",
            "Trang web trả về dữ liệu không phải văn bản.",
            status_code=status_code,
            provider_called=True,
            credits=credits,
            provider_status_code=status_code,
        )
    content: str | None
    try:
        content = raw_body.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        content = None
    if content is None:
        raise ScrapingBeeError(
            "SCRAPINGBEE_INVALID_ENCODING",
            "Trang web không trả về nội dung UTF-8 hợp lệ.",
            status_code=status_code,
            provider_called=True,
            credits=credits,
            provider_status_code=status_code,
        )
    full_content_hash = hashlib.sha256(raw_body).hexdigest()
    content = content.lstrip("\ufeff").strip()
    if any(
        not (character.isprintable() or character in "\t\r\n")
        for character in content
    ):
        raise ScrapingBeeError(
            "SCRAPINGBEE_BINARY_CONTENT",
            "Trang web trả về dữ liệu không phải văn bản.",
            status_code=status_code,
            provider_called=True,
            credits=credits,
            provider_status_code=status_code,
        )
    if output_content_type == "application/json":
        # The live Markdown endpoint sometimes sends this transport MIME while
        # returning plain Markdown. A real JSON value is an unexpected envelope
        # and must not enter the evidence path.
        try:
            json.loads(content)
        except json.JSONDecodeError:
            pass
        else:
            raise ScrapingBeeError(
                "SCRAPINGBEE_UNEXPECTED_JSON_BODY",
                "ScrapingBee trả về JSON thay vì nội dung Markdown.",
                status_code=status_code,
                provider_called=True,
                credits=credits,
                provider_status_code=status_code,
            )
    if not content:
        raise ScrapingBeeError(
            "SCRAPINGBEE_EMPTY_CONTENT",
            "Trang web không có nội dung văn bản để sử dụng.",
            status_code=status_code,
            provider_called=True,
            credits=credits,
            provider_status_code=status_code,
        )
    if len(content) > max_content_chars:
        content = content[:max_content_chars].rstrip()

    return ScrapedPage(
        url=resolved_url,
        content=content,
        content_type=target_content_type,
        status_code=status_code,
        credits=credits,
        fetched_at=datetime.now(timezone.utc),
        response_bytes=len(raw_body),
        full_content_hash=full_content_hash,
        initial_status_code=initial_status_code,
        resolved_url_verified=True,
    )
