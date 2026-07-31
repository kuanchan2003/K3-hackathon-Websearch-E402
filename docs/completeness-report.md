# Báo cáo độ hoàn thiện — 2026-07-31

## Kết luận

| Mức đánh giá | Mức hoàn thiện | Nhận định |
|---|---:|---|
| Backend RAG theo phạm vi pha này | **~90%** | PDF text + web-crawl corpus + prompt/citation/session context chạy end-to-end |
| MVP kỹ thuật toàn bộ `req/imple.md` | **~72%** | Live search/crawler orchestration, auth/enrollment và frontend mới đang để pha sau |
| Production-ready | **~48%** | Chưa có queue, PostgreSQL/Qdrant, malware scan, SSO, OpenTelemetry hay HA |
| Artifact hackathon | **~65%** | Có code/spec/eval; chưa có user validation, phân công thật và AI trace live |

Không dùng một tỷ lệ duy nhất vì “demo chạy được” và “đạt kiến trúc production” là hai
chuẩn khác nhau.

## OpenRouter GPT-4o mini

- Provider: `openrouter`
- Model: `openai/gpt-4o-mini`
- Endpoint: `https://openrouter.ai/api/v1/chat/completions`
- Dense embedding tùy chọn: `openai/text-embedding-3-small` qua
  `https://openrouter.ai/api/v1/embeddings`; sparse fallback luôn khả dụng.
- Web tool: `openrouter:web_search`, engine Exa, tối đa 1 search/5 kết quả.
- Cấu hình hiện tại: `ai_enabled=false` vì `OPENROUTER_API_KEY` chưa được điền.
- Đã kiểm thử contract bằng mock: chat model, embedding model, URL, auth header,
  evidence ID, server tool, citation parsing và fail-closed.
- Chưa được tính là “AI call thật” cho đến khi chạy với key hợp lệ và lưu trace đã
  redacted.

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
| 10 | Chưa chứng minh live | Mock web citation pass; chưa có OpenRouter key để đo ≥90% |
| 11 | Đạt cho PDF/crawl | Prompt tách PDF/web crawl, citation theo evidence ID; live chưa đo |
| 12 | Đạt MVP | File/content/chunk/embedding version; tự reindex khi model/version chưa khớp |
| 13 | Đạt MVP | Audit ingestion/query/retrieval/consent/web; chưa xuất OpenTelemetry |
| 14 | Đạt | Feature flag default off và kill switch độc lập |
| 15 | Một phần | PyMuPDF→PyPDF và dense→sparse fallback; live search provider để pha sau |

## Kết quả xác minh

```text
pytest -q
30 passed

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
session follow-up và bảo đảm offline crawl RAG không gọi live Web Search. Kết quả vẫn
**không đồng nghĩa** human answer correctness hoặc live web citation accuracy đạt 100%.

Smoke test:

- `/api/v1/health`: HTTP 200, provider/model đúng.
- `/api/v1/documents`: hai tài liệu ACTIVE.
- Local query trang 8: `LOCAL_ANSWERABLE`, citation PDF hợp lệ.
- PDF response: `application/pdf`, `Content-Disposition: inline`.
- Trang desktop/mobile render không còn overflow ngang thấy được ở ảnh smoke.
- `docker compose config --quiet`: hợp lệ.
- `python -m pip check`: không có dependency hỏng.

## Việc còn thiếu theo ưu tiên

1. Điền `OPENROUTER_API_KEY`, reindex để kiểm thử GPT-4o mini và dense embedding thật;
   hiện chỉ contract mock + deterministic fallback vì key đang trống.
2. Hoàn thiện crawler orchestration và quy trình live Web Search/consent ở pha sau.
3. Thay frontend hiện tại bằng HTML shell VLearn do chủ dự án cung cấp ở pha sau.
4. Thay header demo bằng SSO + enrollment/permission service.
5. Chuyển SQLite scan sang Qdrant/pgvector và thêm reranker nếu quy mô corpus tăng.
6. Chấm claim-to-citation bằng người cho local và web; bổ sung ≥10 case có provenance
   chatlog theo quy định bảo mật.
7. Tích hợp PDF.js để đồng bộ chính xác trang/selection; iframe native không báo lại
   khi người dùng cuộn bên trong viewer.
8. Bổ sung user validation thật, changelog, tên/phân công và reflection trước khi nộp.
9. Commit toàn bộ artifact; hiện các file implementation vẫn chưa nằm trong lịch sử Git.

## Ranh giới đã chốt cho pha này

- “OCR” được hiểu là trích text layer bằng thư viện; không nhận dạng chữ trong ảnh.
- `crawled-sources` chỉ index dữ liệu đã được crawler khác fetch; backend không tự mở URL.
- `use_crawled_content=true` chỉ truy xuất SQLite nội bộ, không phải consent cho live web.
- Frontend hiện tại được giữ nguyên để chờ HTML inspect từ VLearn.
