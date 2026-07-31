# VLearn Deep Dive

AI Tutor **local-first** cho học viên VLearn: trích xuất và lập chỉ mục PDF, tiếp nhận
nội dung do crawler đưa về, truy xuất hybrid, rồi trả lời bằng GPT-4o mini qua
OpenRouter với citation theo đúng chunk/file/trang/URL.

Trạng thái kiểm tra chi tiết: [`docs/completeness-report.md`](docs/completeness-report.md).

![Python](https://img.shields.io/badge/Python-3.12-173f3f)
![FastAPI](https://img.shields.io/badge/FastAPI-0.116-2d826c)
![Storage](https://img.shields.io/badge/Storage-SQLite-ef6a3a)

## Chạy nhanh

Yêu cầu: Python 3.12+.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
Push-Location codebase/frontend
npm ci
npm run build
Pop-Location
uvicorn codebase.backend.app:app --reload
```

Mở <http://localhost:8000>, sau đó chọn **Nạp slide mẫu** hoặc tải một PDF lên.

Không có `OPENROUTER_API_KEY`, toàn bộ ingestion, retrieval, quality gate, citation,
consent và UI vẫn chạy; câu trả lời local dùng bộ tổng hợp trích xuất có kiểm soát.
Để bật lời gọi AI và dense embedding thật:

```powershell
$env:OPENROUTER_API_KEY="..."
$env:OPENROUTER_MODEL="openai/gpt-4o-mini"
$env:OPENROUTER_EMBEDDING_MODEL="openai/text-embedding-3-small"
$env:RAG_EMBEDDINGS_ENABLED="true"
uvicorn codebase.backend.app:app --reload
```

`openai/gpt-4o-mini` là model sinh câu trả lời. Embedding là model chuyên dụng, gọi
qua cùng OpenRouter API; nếu không có key/provider, retrieval tự hạ xuống
BM25 + lexical n-gram. Web Search live vẫn có hai lớp chặn độc lập:

```dotenv
WEB_SEARCH_ENABLED=true
WEB_SEARCH_KILL_SWITCH=false
```

### Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

## Luồng đã triển khai

```text
Upload PDF
  → validation + text-layer extraction
  → PyMuPDF / PyPDF fallback (không dùng OCR model)
  → quality gate + sentence-aware page chunks
  → dense embedding qua OpenRouter (nếu bật) / sparse fallback
  → SQLite document/page/chunk index

Crawled content (đã fetch ở quy trình khác)
  → POST URL + title + content + crawl metadata
  → sanitize + version + semantic chunks
  → kho web_crawl riêng, không tự gọi Internet

Tutor query
  → permission + page/selection/recent-session context builder
  → query router
  → hybrid dense + BM25 + lexical retrieval
  → page/document/selected-text boosting + diversity
  → retrieval quality gate
  ├─ LOCAL_ANSWERABLE → local answer + PDF citation
  ├─ local thiếu → truy xuất kho web_crawl đã index, không gọi mạng
  │    → PDF-only / crawl-only / PDF + crawl, nguồn luôn tách riêng
  ├─ kho local + crawl vẫn thiếu
  │    → local limited answer → consent required cho live search
  │    → granted → OpenRouter openrouter:web_search → separated citations
  └─ extraction/index/retrieval failure → explicit error, không tự tìm web
```

Các quyết định bắt buộc trong `req/imple.md` đã được ánh xạ chi tiết tại
[`spec.md`](spec.md).

## API chính

| Method | Endpoint | Chức năng |
|---|---|---|
| `POST` | `/api/v1/courses/{course_id}/documents` | Upload, extract và index PDF |
| `GET` | `/api/v1/documents` | Danh sách tài liệu đã index |
| `GET` | `/api/v1/documents/{id}/status` | Trạng thái ingestion |
| `GET` | `/api/v1/documents/{id}/file` | PDF viewer source có scope khóa học |
| `POST` | `/api/v1/courses/{course_id}/crawled-sources` | Index nội dung đã được crawler fetch |
| `GET` | `/api/v1/courses/{course_id}/crawled-sources` | Liệt kê kho web crawl của khóa học |
| `POST` | `/api/v1/tutor/query` | Local retrieval luôn chạy trước |
| `POST` | `/api/v1/tutor/web-consent` | Consent một lần, kiểm soát ở backend |
| `GET` | `/api/v1/metrics` | Metrics MVP |
| `GET` | `/api/v1/audit` | Audit ingestion/retrieval/consent/web |
| `GET` | `/docs` | OpenAPI UI của FastAPI |

Endpoint `crawled-sources` **không fetch URL**. Crawler bên ngoài phải gửi nội dung:

```json
{
  "url": "https://example.edu/article",
  "title": "Tên bài viết",
  "content": "Nội dung text hoặc markdown đã crawl...",
  "crawled_at": "2026-07-31T00:00:00+07:00",
  "published_at": "2026-07-30T00:00:00+07:00",
  "language": "vi",
  "authority_score": 0.8
}
```

`POST /api/v1/tutor/query` mặc định dùng `use_crawled_content: true`. Đặt `false` khi
muốn ép chế độ PDF-only; cờ này không cấp quyền live Web Search.

## Kiểm thử

```powershell
pytest -q
python -m scripts.seed_demo
python -m scripts.run_eval
```

30 test tự động bao phủ page/session-aware retrieval, freshness/ambiguity/OOS,
cross-course leakage, PDF không có text layer, real-PDF ingestion, crawl-only và
PDF+crawl RAG, prompt injection, hallucinated evidence ID, retrieval failure,
consent và OpenRouter chat/embedding contract.
`eval/golden_set.json` chứa 20 case có status/flow/trang citation kỳ vọng duy nhất;
kết quả có metadata được lưu tại `eval/latest_results.json`.

## Cấu trúc

```text
codebase/
├── backend/
│   ├── app.py            # FastAPI + endpoints
│   ├── ingestion.py      # PDF extraction, quality, chunking, versioning
│   ├── web_ingestion.py  # index nội dung đã crawl, không fetch URL
│   ├── embedding_service.py # OpenRouter dense embeddings + fallback
│   ├── retrieval.py      # dense/BM25/lexical hybrid, quality gate
│   ├── orchestrator.py   # workflow, consent state, audit, citation validation
│   ├── ai_service.py     # OpenRouter GPT-4o mini + controlled web search
│   └── database.py       # SQLite schema
├── frontend/             # PDF reader + Tutor UI
└── storage/              # runtime only, không commit
eval/                     # golden set + runner output
tests/                    # automated tests
req/imple.md              # tài liệu thiết kế kỹ thuật gốc
```

## Phạm vi MVP và phần optional

- Working: PDF text extraction, versioned PDF/web-crawl chunks, hybrid retrieval,
  session/page context, evidence-ID prompt, citation fail-closed, OpenRouter
  generation/embedding contract và deterministic fallback.
- Theo phạm vi đã chốt, hệ thống **không OCR ảnh**. PDF ảnh/rỗng trả
  `NO_TEXT_LAYER`; PDF có text ngắn vẫn được index.
- Quy trình crawler/live Web Search và frontend VLearn inspect-shell sẽ hoàn thiện ở
  giai đoạn sau; endpoint hiện tại chỉ nhận nội dung đã crawl từ bên ngoài.
- Production extension: PostgreSQL/Qdrant, queue worker, malware scanner, SSO/enrollment
  service, reranker/cross-encoder và OpenTelemetry exporter.

## Bảo mật

- Không commit `.env`, API key hay runtime PDF trong `codebase/storage/`.
- SQL luôn lọc `course_id`, version active và trạng thái index.
- Payload `web_search: true` không thể tự bật web; chỉ endpoint consent mới cấp quyền.
- Consent gắn với `request_id`, `user_id`, hash câu hỏi, TTL và scope `single_query`.
- PDF/selected text dài không được gửi sang web search; chỉ câu hỏi đã làm sạch và tóm
  tắt local giới hạn độ dài.
- Nội dung web được prompt coi là untrusted và citation URL được validate trước khi trả.

## Nhóm

Điền mã học viên, tên và phân công thật trước khi nộp:

| Thành viên | Phân công |
|---|---|
| _TBD_ | Product/evidence |
| _TBD_ | Backend/RAG |
| _TBD_ | Frontend/demo |
| _TBD_ | Eval/validation |
