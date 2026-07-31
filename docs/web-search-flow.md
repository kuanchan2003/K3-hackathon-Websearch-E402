# Luồng Live Web Search của VLearn Deep Dive

## 1. Mục tiêu

Live Web Search chỉ bổ sung phần mà PDF và kho nội dung web đã crawl không đủ trả
lời. Nó không thay thế local RAG, không âm thầm ghi đè tài liệu khóa học và không
được kích hoạt chỉ bằng cờ `web_search` từ client.

Phiên bản hiện tại dùng:

- Model sinh và tổng hợp: `openai/gpt-4o-mini` qua OpenRouter.
- Server tool: `openrouter:web_search`.
- Search engine mặc định: Exa.
- Content fetcher tùy chọn: ScrapingBee HTML API; chỉ nhận URL công khai đã qua
  policy, không nhận câu hỏi/PDF.
- Tối đa một lượt search, năm kết quả và 2.500 ký tự excerpt mỗi kết quả.
- Hai model pass tách biệt, với bước fetch/lọc nội dung không dùng model nằm giữa:
  retrieval → ScrapingBee/library processing → grounded synthesis.

Frontend chưa nằm trong phạm vi pha này. Response API đã chứa đủ state và
`web_search_plan` để nối vào modal consent của giao diện VLearn sau này.

## 2. Luồng tổng thể

```mermaid
flowchart TD
    A[User query] --> B[Auth/course gate]
    B --> C[PDF hybrid RAG]
    C --> D{Đủ bằng chứng?}
    D -- Có --> E[Local answer + PDF citation]
    D -- Không --> F[Kho web đã crawl]
    F --> G{Đủ bằng chứng?}
    G -- Có --> H[Grounded PDF/crawl answer]
    G -- Không --> I{Safety + scope + pipeline health}
    I -- Unsafe/unsupported --> J[Refuse; không search]
    I -- Retrieval/extraction lỗi --> K[System/document error; không search]
    I -- Partial/OOS/fresh/external --> L[Build + redact search plan]
    L --> M[CONSENT_PENDING]
    M -- Denied/expired --> N[Local limited answer]
    M -- Granted --> O[Atomic AUTHORIZED → RUNNING]
    O --> P[OpenRouter web tool: đúng 1 search]
    P --> Q[Candidate URL/domain policy]
    Q --> R{ScrapingBee configured?}
    R -- Có --> X[Fetch tối đa N public URLs; không retry]
    X --> Y[Final URL/DNS/content/injection policy]
    R -- Không --> Z[Validated Exa excerpts]
    Y --> AA[Relevant, redacted excerpts]
    Z --> AA
    AA --> AB[Evidence IDs W1..Wn]
    AB --> S[GPT-4o mini synthesis; không có tool]
    S --> T[Claim-to-evidence structural validation]
    T -- Pass --> U[Separated local + web answer]
    T -- Fail/provider error --> V[Local limited fallback]
```

## 3. State machine

| State | Ý nghĩa | Chuyển tiếp hợp lệ |
|---|---|---|
| `CONSENT_PENDING` | Local/crawl chưa đủ, chờ quyết định | `DENIED`, `EXPIRED`, `AUTHORIZED` |
| `AUTHORIZED` | Consent hợp lệ, chưa có worker/caller nhận | `RUNNING` |
| `RUNNING` | Một caller đã atomic-claim lượt tìm | `SUCCEEDED`, `FAILED` |
| `SUCCEEDED` | Citation đã qua policy và answer đã validate | Terminal; replay trả kết quả cache |
| `FAILED` | Provider/source/citation policy thất bại | Terminal; replay trả lỗi cache |
| `DENIED` | Người dùng từ chối | Terminal; provider call bằng 0 |
| `EXPIRED` | Request hoặc consent quá TTL | Terminal; provider call bằng 0 |

`web_consents` giữ quyết định người dùng. `web_search_runs` giữ trạng thái thực thi.
Hai khái niệm này không được gộp: consent hợp lệ không đồng nghĩa provider đã chạy
thành công.

## 4. Query plan và informed consent

Backend tạo plan trước khi xin consent:

```json
{
  "version": "web-query-plan-v3",
  "query": "Ứng dụng self-attention mới nhất... Trọng tâm cần bổ sung: ứng dụng mới",
  "generated_queries": ["Ứng dụng self-attention mới nhất..."],
  "concepts": ["ứng", "dụng", "self", "attention"],
  "date_hints": [],
  "freshness_required": true,
  "requested_source_types": ["official_documentation"],
  "query_hash": "sha256...",
  "provider": "OpenRouter",
  "engine": "exa",
  "model": "openai/gpt-4o-mini",
  "search_tool_choice": "required",
  "max_searches": 1,
  "max_results": 5,
  "content_fetch_provider": "ScrapingBee",
  "content_fetch_required": false,
  "content_fetch_max_pages": 3,
  "content_fetch_render_js": false,
  "content_fetch_max_content_chars": 20000,
  "content_fetch_evidence_max_chars": 4000,
  "content_fetch_dns_validation": true,
  "content_fetch_require_resolved_url": true,
  "content_fetch_shared_data": ["validated_candidate_urls"],
  "content_fetch_output_shared_with": ["OpenRouter"],
  "redaction_count": 0,
  "shared_data": ["sanitized_question", "missing_aspects"],
  "excluded_data": [
    "pdf_chunks",
    "selected_text",
    "conversation_history",
    "local_answer"
  ],
  "single_use": true,
  "consent_ttl_minutes": 30
}
```

Sanitizer loại:

- Email và số điện thoại.
- API key, bearer token.
- Student/account ID theo nhãn phổ biến.
- URL localhost, private IP, link-local và hostname nội bộ.
- Control character.

Backend lưu hash của câu hỏi gốc và hash của search plan. Ngay trước outbound call,
backend kiểm tra lại user, course, request, TTL, hai hash, plan version và trạng thái
atomic của run.

Hash plan còn bind provider/endpoint fetch, required-vs-optional, số trang, render JS,
giới hạn nội dung, DNS/final-URL policy và version extractor. Thay đổi cấu hình sau
preview làm consent cũ mất hiệu lực. Nếu `SCRAPINGBEE_REQUIRED=true` nhưng không có
API key, backend báo `web_unavailable` trước khi tạo consent.

Không có PDF chunk, selected text, local answer hoặc lịch sử hội thoại trong hai
request của luồng live search. Lưu ý riêng: khi bật AI/dense RAG, luồng local
generation/embedding của hệ thống vẫn dùng OpenRouter theo cấu hình sản phẩm; consent
ở đây chỉ dành cho việc gửi truy vấn sang live search.

## 5. Hai pass OpenRouter

### Pass 1 — retrieval

Payload chứa search plan đã làm sạch và:

```json
{
  "model": "openai/gpt-4o-mini",
  "tools": [{
    "type": "openrouter:web_search",
    "parameters": {
      "engine": "exa",
      "max_results": 5,
      "max_total_results": 5,
      "max_uses": 1,
      "max_characters": 2500
    }
  }],
  "tool_choice": "required",
  "max_tool_calls": 1,
  "provider": {
    "data_collection": "deny"
  }
}
```

Backend không dùng phần answer của pass 1. Chỉ `url_citation` annotations và excerpt
được đưa sang source policy. Backend hỗ trợ cả schema tài liệu
`usage.server_tool_use.web_search_requests` và schema beta live
`usage.server_tool_use_details`; số request/requested/executed phải thống nhất và
bằng đúng `1`, nếu không sẽ fail-closed.

### Bước giữa — ScrapingBee content fetch

Khi có `SCRAPINGBEE_API_KEY`, backend ưu tiên tối đa ba candidate thuộc các domain
khác nhau. Mỗi request:

- Dùng HTML API qua HTTPS + Bearer header; không gửi cookie, session, POST body,
  `js_scenario`, AI extraction hoặc câu hỏi của người dùng.
- Mặc định `return_page_markdown=true`, `render_js=false`,
  `block_resources=true`, `block_ads=true`, timeout 15 giây và không retry.
- Prevalidate HTTPS/443, hostname và DNS public; sau fetch, kiểm lại
  `Spb-resolved-url`, DNS, allowlist/excludelist và authority của domain cuối.
- Reject PDF/image/archive/binary, UTF-8 lỗi, response quá lớn hoặc thiếu
  `Spb-resolved-url`; final URL luôn fail-closed.
- ScrapingBee đôi khi gắn transport MIME `application/json` cho body Markdown.
  Trường hợp này chỉ được nhận nếu target MIME vẫn là HTML/text, body là UTF-8
  printable và không parse được thành một JSON value thật.
- Scan toàn nội dung cho prompt injection, redact PII/secret, chia câu và chọn đoạn
  liên quan query; tối đa 4.000 ký tự/source.

`required=false` cho phép từng URL lỗi fallback về Exa excerpt đã qua policy.
`required=true` chỉ cho evidence do ScrapingBee fetch thành công; cần ít nhất một
nguồn đạt policy. Nội dung live không được tự ghi vào shared `crawled_sources`.

ScrapingBee chỉ cung cấp URL đầu/cuối, không cung cấp toàn bộ redirect chain. Vì vậy
hệ thống không tuyên bố đã kiểm DNS từng redirect hop; nó kiểm candidate trước fetch
và URL cuối do provider trả về.

### Pass 2 — grounded synthesis

Pass 2 không có tool. GPT-4o mini chỉ nhận:

- Câu hỏi đã redact.
- Evidence đã qua policy với ID `W1`, `W2`, ...
- Title, canonical URL, ngày nếu có, authority score và excerpt giới hạn.

Mỗi đoạn/gạch đầu dòng có thông tin thực tế phải kết thúc bằng `[Wn]`. Validator
chỉ cho ba heading cố định, gom soft-wrap, chặn citation giữa đoạn/link giả/ID lạ và
lọc claim “mới nhất/tiên tiến nhất/xếp hạng hiện tại” khi evidence không có ngày.
Draft không đạt contract được phép synthesis lại tối đa một lần; pass repair không có
tool nên tổng số web search vẫn luôn là một.

## 6. Source policy

Một citation live web chỉ hợp lệ khi:

1. URL dùng HTTPS (có thể nới bằng cấu hình trong môi trường kiểm soát).
2. Có hostname hợp lệ, không có username/password trong URL.
3. Không trỏ tới localhost, private/reserved/link-local IP, `.local` hoặc `.internal`.
4. Không dùng non-standard port.
5. Qua allowlist/excludelist domain nếu được cấu hình.
6. Reject query key nhạy cảm như token/key/auth/session/signature/email; canonicalize
   phần còn lại bằng cách bỏ fragment, `utm_*`, `fbclid`, `gclid` và tracking key.
7. Có excerpt không rỗng để làm evidence.
8. Excerpt không chứa pattern prompt injection đã biết.
9. Authority score đạt ngưỡng.

Thứ tự authority:

1. Chính phủ, đại học, tiêu chuẩn, paper và tài liệu gốc.
2. Tài liệu kỹ thuật chính thức.
3. Website chuyên ngành.
4. Community source chỉ là nguồn bổ sung.

ScrapingBee dereference URL ở hạ tầng bên thứ ba; backend vẫn chặn private/mixed DNS
trước outbound và kiểm lại URL cuối. Chỉ public pre-login page được phép; không gửi
credential để vượt login/paywall.

## 7. Reconciliation và answer contract

Kết quả luôn tách:

```text
## Theo tài liệu VLearn
...

## Thông tin tham khảo bên ngoài
...

## Nguyên tắc đối chiếu
Nguồn web không ghi đè nội dung chính thức của khóa học.
```

Quan hệ đang persist:

- `extends`: web bổ sung kiến thức.
- `updates`: câu hỏi yêu cầu nội dung mới/gần đây/năm cụ thể.
- `supports`, `contradicts`, `unrelated`: schema đã sẵn sàng cho claim-level
  reconciliation tiếp theo.

Phiên bản hiện tại validate chặt liên kết cấu trúc claim → evidence ID, nhưng chưa
chứng minh semantic entailment bằng một verifier độc lập. Trước production nên thêm
claim extractor/verifier và golden evaluation để đạt citation precision tối thiểu
90%, đặc biệt cho `contradicts`.

## 8. Error policy

| Mã | Hành vi |
|---|---|
| `WEB_SEARCH_DISABLED` | Không outbound; giữ local answer |
| `WEB_PROVIDER_NOT_CONFIGURED` | Không outbound; báo cấu hình |
| `WEB_RATE_LIMITED` | Không retry mù; giữ local answer |
| `WEB_PROVIDER_TIMEOUT` | Không retry sau ambiguous send; tránh search/tính phí trùng |
| `WEB_PROVIDER_AUTH_ERROR` | Không retry; báo quản trị |
| `WEB_PROVIDER_UNAVAILABLE` | Giữ local answer |
| `WEB_TOOL_CALL_CONTRACT_FAILED` | Fail nếu tool không chạy đúng một lần |
| `WEB_NO_TRUSTED_SOURCES` | Không persist web evidence |
| `WEB_CITATION_VALIDATION_FAILED` | Không xuất web claim |
| `WEB_CONTENT_FETCH_NOT_CONFIGURED` | Required fetch thiếu cấu hình; không chạy |
| `WEB_CONTENT_FETCH_FAILED` | Không có trang ScrapingBee nào đạt content/source policy |

Raw response body của OpenRouter/ScrapingBee và full page text không được trả cho
client hoặc ghi vào audit. Audit chỉ lưu mã lỗi, run/query hash, usage, latency,
hash/độ dài excerpt và metadata fetch không chứa credential.

Ứng dụng không tự retry một request đã có khả năng tới search provider, vì timeout
có thể đã phát sinh chi phí. OpenRouter vẫn có provider fallback ở tầng routing.
Người dùng cần một request/consent mới cho lần thử mới sau terminal failure.

## 9. Persistence và API

### Bảng

- `web_consents`: scope, user/request/query hash, search plan hash/version, TTL,
  `consumed_at`, `search_run_id`.
- `web_search_runs`: state, provider/engine/model, tool calls, result/citation count,
  token count, redaction count, fetch aggregate/known credits/unknown-cost count,
  latency, error code và terminal response cache.
- `web_fetch_attempts`: rank, URL/domain đầu-cuối, status/error, HTTP/content metadata,
  hash/độ dài, credits nullable, latency và policy version; không lưu raw page/API key.
- `retrieved_evidence`: canonical URL, domain, content hash, authority, relationship,
  provider/fetch status và published/accessed time.

### Endpoint

| Method | Endpoint | Công dụng |
|---|---|---|
| `POST` | `/api/v1/tutor/query` | Local/crawled RAG; trả `web_search_plan` nếu cần consent |
| `POST` | `/api/v1/tutor/web-consent` | Ghi quyết định và atomic-start live search |
| `GET` | `/api/v1/tutor/web-search/{request_id}` | Trạng thái/usage của run theo user |
| `GET` | `/api/v1/metrics` | Tổng run, status và tool call |
| `GET` | `/api/v1/audit` | Audit kỹ thuật; production phải bảo vệ bằng admin RBAC |

## 10. Cấu hình

```dotenv
WEB_SEARCH_ENABLED=false
WEB_SEARCH_KILL_SWITCH=false
WEB_SEARCH_ENGINE=exa
WEB_SEARCH_MAX_RESULTS=5
WEB_SEARCH_MAX_CHARACTERS=2500
WEB_SEARCH_ALLOWED_DOMAINS=
WEB_SEARCH_EXCLUDED_DOMAINS=
WEB_SEARCH_REQUIRE_HTTPS=true
WEB_SEARCH_MIN_AUTHORITY=0.45
WEB_SEARCH_MAX_RUNS_PER_HOUR=10
CONSENT_TTL_MINUTES=30

OPENROUTER_DATA_COLLECTION=deny
OPENROUTER_ZDR=false

SCRAPINGBEE_API_KEY=
SCRAPINGBEE_BASE_URL=https://app.scrapingbee.com/api/v1
SCRAPINGBEE_REQUIRED=false
SCRAPINGBEE_RENDER_JS=false
SCRAPINGBEE_DNS_VALIDATION=true
SCRAPINGBEE_TIMEOUT_MS=15000
SCRAPINGBEE_MAX_PAGES=3
SCRAPINGBEE_MAX_CONTENT_CHARS=20000
WEB_EVIDENCE_MAX_CHARS=4000
```

`OPENROUTER_ZDR=true` siết routing về endpoint Zero Data Retention nhưng có thể giảm
số provider khả dụng.

HTML API của ScrapingBee không được mô tả là zero-retention. Theo thông báo GDPR của
nhà cung cấp, request/query metadata được log khoảng 14 ngày còn response content
không được log. DPA vẫn đặt trách nhiệm về cơ sở xử lý/notice cho khách hàng khi
trang công khai chứa dữ liệu cá nhân. Vì vậy consent phải nói rõ cả hai vendor và chỉ
gửi/lưu dữ liệu tối thiểu.

Tài liệu vendor dùng để khóa contract:

- [OpenRouter Web Search server tool](https://openrouter.ai/docs/guides/features/server-tools/web-search)
- [OpenRouter provider routing/data policy](https://openrouter.ai/docs/guides/routing/provider-selection)
- [ScrapingBee HTML API](https://www.scrapingbee.com/documentation/)
- [ScrapingBee GDPR notice](https://www.scrapingbee.com/gdpr/)
- [ScrapingBee Data Processing Agreement](https://www.scrapingbee.com/data-processing-agreement/)

## 11. Điều kiện bật production

Các mục còn cần hạ tầng ngoài repo:

- JWT/SSO principal thật thay cho `X-User-Id` demo.
- Enrollment/ACL service và re-authorization theo course.
- Admin RBAC cho metrics/audit.
- Claim-level semantic verifier và conflict evaluation.
- Retention/purge policy, encryption/backup policy cho dữ liệu request.
- Rate limit/quota dùng Redis hoặc gateway nếu chạy nhiều instance.
- Live canary test với API key thật và budget riêng.
