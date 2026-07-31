# Báo cáo độ hoàn thiện — 2026-07-31

## Kết luận

| Mức đánh giá | Mức hoàn thiện | Nhận định |
|---|---:|---|
| Backend RAG + Live Search | **~98%** | PDF/crawl RAG và controlled search + ScrapingBee đã chạy live end-to-end |
| MVP kỹ thuật toàn bộ `req/imple.md` | **~83%** | Còn crawler định kỳ/shared ingestion, auth/enrollment và frontend VLearn |
| Production-ready | **~55%** | Còn SSO/RBAC, semantic verifier, queue/Redis, PostgreSQL/vector DB, telemetry và HA |
| Artifact hackathon | **~78%** | Có code/spec/eval/web flow và báo cáo live E2E; chưa có user validation/phân công thật |

Không dùng một tỷ lệ duy nhất vì “demo chạy được” và “đạt kiến trúc production” là hai
chuẩn khác nhau.

## OpenRouter GPT-4o mini

- Provider: `openrouter`
- Model: `openai/gpt-4o-mini`
- Endpoint: `https://openrouter.ai/api/v1/chat/completions`
- Dense embedding tùy chọn: `openai/text-embedding-3-small` qua
  `https://openrouter.ai/api/v1/embeddings`; sparse fallback luôn khả dụng.
- Web tool: `openrouter:web_search`, engine Exa, tối đa 1 search/5 kết quả; retrieval
  và grounded synthesis là hai pass riêng.
- Search payload dùng `data_collection=deny`, query redaction, URL/domain/excerpt
  policy và evidence ID `Wn`.
- Optional ScrapingBee HTML API tải tối đa ba candidate URL công khai sau consent;
  final URL/DNS/content/injection policy chạy trước GPT-4o mini synthesis.
- `.env` cục bộ có credential hợp lệ và đã bật live search sau khi canary pass;
  `.env.example` vẫn mặc định `false`. Canary giới hạn domain `openrouter.ai`.
- Đã kiểm thử contract bằng mock: chat model, embedding model, URL, auth header,
  evidence ID, server-tool usage count, PII/token redaction, URL/private-IP policy,
  ScrapingBee Bearer/final URL/content/cost, two-pass citation parsing và fail-closed.
- Đã chạy AI call thật cho hai câu local và một canary ngoài slide. Canary đạt
  `SUCCEEDED`: 1 search, 3 citation, ScrapingBee 2/2 trang và 2 credits. Chi tiết ở
  [`live-e2e-report-2026-07-31.md`](live-e2e-report-2026-07-31.md).

## 15 tiêu chí nghiệm thu kỹ thuật

| # | Trạng thái | Bằng chứng / khoảng trống |
|---:|---|---|
| 1 | Đạt | Hai slide 29 trang được extract/index tự động bằng thư viện PDF |
| 2 | Đạt theo scope mới | Không dùng OCR model; PDF ảnh/rỗng trả `NO_TEXT_LAYER`, không giả kết quả |
| 3 | Đạt | Chunk giữ document/source/chunk ID, page/URL, hash và content version |
| 4 | Đạt | Có document/page/selected-text/session-context boosting |
| 5 | Đạt | Mọi query qua local retrieval trước quality gate/consent |
| 6 | Đạt | Web chỉ gọi từ endpoint consent; payload `web_search=true` không cấp quyền |
| 7 | Đạt cơ bản | Tách OOS/extraction/index/retrieval failure; lỗi retrieval được fail-closed |
| 8 | Đạt trong test | Cross-course leakage = 0 ở test bắt buộc |
| 9 | Một phần | Golden set kiểm tra đúng document + trang đạt 100%; chưa có human claim grading |
| 10 | Đạt canary, chưa đủ mẫu | Live two-pass citation pass; chưa có human set đủ lớn để đo ≥90% |
| 11 | Đạt contract | PDF/crawl/live tách nguồn; live claim gắn `Wn`, chưa có semantic verifier độc lập |
| 12 | Đạt MVP | File/content/chunk/embedding version; tự reindex khi model/version chưa khớp |
| 13 | Đạt MVP | Audit ingestion/query/retrieval/consent/web; chưa xuất OpenTelemetry |
| 14 | Đạt | Feature flag default off và kill switch độc lập |
| 15 | Đạt MVP | PyMuPDF→PyPDF, dense→sparse, live failure→local fallback; chưa có multi-instance circuit breaker |

## Kết quả xác minh

```text
pytest -q
166 passed

python -m scripts.seed_demo
d1-slide-hackathon.pdf: 29 pages, 29 chunks, ACTIVE
d2-slide-hackathon.pdf: 29 pages, 29 chunks, ACTIVE

python -m scripts.run_eval
20/20 passed
scope_accuracy=1.0
flow_accuracy=1.0
citation_page_accuracy=1.0
no_web_without_consent_rate=1.0
```

Golden set kiểm tra đúng cả `document_id` và trang. Test bổ sung phủ crawl-only,
PDF+crawl, nguồn inactive/version cũ, prompt injection, hallucinated evidence ID,
session follow-up, PII/token redaction, unsafe URL, provider 429 sanitization và bảo
đảm offline crawl RAG không gọi live Web Search. Kết quả vẫn
**không đồng nghĩa** human answer correctness hoặc live web citation accuracy đạt 100%.

Smoke test:

- `/api/v1/health`: HTTP 200, provider/model đúng.
- `/api/v1/documents`: hai tài liệu ACTIVE.
- Local query trang 8: `LOCAL_ANSWERABLE`, citation PDF hợp lệ.
- Tóm tắt Day 1 trang 10 và Day 2 trang 27: `direct_page`,
  `LOCAL_ANSWERABLE`, confidence `1.0`, không tạo Web Search consent.
- PDF response: `application/pdf`, `Content-Disposition: inline`.
- Trang desktop/mobile render không còn overflow ngang thấy được ở ảnh smoke.
- `docker compose config --quiet`: hợp lệ.
- `python -m pip check`: không có dependency hỏng.
- Live canary: `consent_required → SUCCEEDED`, 1 search, 3 citation, ScrapingBee
  2/2 fetch; replay không phát sinh outbound call mới.

## Việc còn thiếu theo ưu tiên

1. Mở rộng live/human evaluation cho nhiều domain và câu hỏi để đo citation
   precision ≥90%, theo dõi token/credits và hiệu chỉnh authority policy.
2. Thay frontend hiện tại bằng HTML shell VLearn do chủ dự án cung cấp ở pha sau.
3. Thay header demo bằng SSO + enrollment/permission service.
4. Chuyển SQLite scan sang Qdrant/pgvector và thêm reranker nếu quy mô corpus tăng.
5. Thêm semantic claim verifier/reconciliation cho `contradicts`; chấm bằng người và
   bổ sung ≥10 case có provenance
   chatlog theo quy định bảo mật.
6. Tích hợp PDF.js để đồng bộ chính xác trang/selection; iframe native không báo lại
   khi người dùng cuộn bên trong viewer.
7. Bổ sung user validation thật, changelog, tên/phân công và reflection trước khi nộp.
8. Commit toàn bộ artifact; hiện các file implementation vẫn chưa nằm trong lịch sử Git.

## Ranh giới đã chốt cho pha này

- “OCR” được hiểu là trích text layer bằng thư viện; không nhận dạng chữ trong ảnh.
- `crawled-sources` chỉ index dữ liệu do crawler định kỳ/admin đưa vào. ScrapingBee
  chỉ fetch live sau consent và không tự promote nội dung vào shared RAG.
- `use_crawled_content=true` chỉ truy xuất SQLite nội bộ, không phải consent cho live web.
- Live Web Search chỉ chạy sau consent, tạo run atomic, dùng query đã redact và không
  gửi PDF chunk/selection/history trong hai pass.
- Frontend hiện tại được giữ nguyên để chờ HTML inspect từ VLearn.
