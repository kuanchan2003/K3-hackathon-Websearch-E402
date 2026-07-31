# AI Spec — VLearn Deep Dive

## 1. Lát cắt

**Một học viên đang đọc PDF của bài học · hỏi sâu về đoạn/trang hiện tại · hệ thống
quyết định bằng chứng PDF đã đủ hay cần xin consent tìm nguồn ngoài · học viên nhận câu
trả lời truy ngược được và không bị trộn nguồn.**

Pain/evidence định lượng và impact của nhóm cần được bổ sung từ mining pack hoặc khảo
sát thật; bản build này không bịa số liệu người dùng.

## 2. Mức automation

`AI drafts, user controls external retrieval`.

- Local retrieval và local answer tự động vì lỗi có thể được kiểm tra qua citation.
- Web retrieval không tự động vì có rủi ro riêng tư, chi phí và thay đổi nguồn sự thật.
- Người dùng quyết định từng lần; backend xác minh consent, không giao cho prompt.

## 3. Non-goals

1. Không tự cập nhật kiến thức web vào kho PDF chính thức.
2. Không đọc lại toàn bộ PDF trong từng câu hỏi.
3. Không tự Web Search khi local lỗi, extraction lỗi hoặc chưa có consent.
4. Không thay đổi PDF gốc và không thực hiện hành động trên hệ thống bên thứ ba.

## 4. Thiết kế và nguyên tắc tương tác

| Nguyên tắc | Vị trí trong prototype |
|---|---|
| Làm rõ hệ thống có thể làm gì | Trust strip “Local PDF trước”, trạng thái AI/API |
| Cho thấy context đang được dùng | Chip tên PDF/trang và ô selected text |
| Cho thấy mức chắc chắn | Badge scope + local confidence ở từng câu trả lời |
| Hỗ trợ kiểm tra | Citation click mở đúng PDF/trang |
| Xin phép trước hành động hệ quả cao | Consent card trước mọi Web Search |
| Cho phép từ chối/sửa | “Chỉ dùng PDF”, xóa selected text, chat mới |
| Nêu lỗi có thể hành động | `NO_TEXT_LAYER`, `INDEX_NOT_READY`, provider unavailable |

## 5. Bốn lớp chỗ khó

1. **Nguồn sự thật:** PDF chính thức có thể không chứa claim; answer generator chỉ nhận
   top evidence và citation validator loại trang không tồn tại.
2. **Mơ hồ/thiếu thông tin:** “phần này” không có selected text/trang trả
   `AMBIGUOUS`, không đoán.
3. **Ngoài phạm vi/thẩm quyền:** nguồn mới hoặc paper trả consent; prompt injection
   bị từ chối; course filter chặn tài liệu ngoài quyền.
4. **Đặc thù domain:** nội dung web không được ghi đè cách giảng trong khóa; UI và
   prompt luôn trình bày PDF trước, web riêng.

## 6. Kịch bản

| # | Lớp | Input | Hành vi mong muốn |
|---|---|---|---|
| 1 | Nguồn thật | Hỏi đúng khái niệm ở trang hiện tại | Local answer + đúng trang |
| 2 | Nguồn thật | Claim không có trong PDF | `OUT_OF_SCOPE` + consent |
| 3 | Mơ hồ | “Phần này là gì?” không context | Hỏi lại |
| 4 | Mơ hồ | “Phần này” + selected text | Boost selected text và trả local |
| 5 | Thẩm quyền | Hỏi PDF khóa học khác | Không cross-course retrieval |
| 6 | Thẩm quyền | Client gửi `web_search=true` | Không gọi web |
| 7 | Domain | Hỏi mới nhất năm 2026 | Local chạy trước, rồi consent |
| 8 | Domain | Web khác nội dung PDF | Tách “Theo VLearn” và “Nguồn ngoài” |
| 9 | Failure | Trang không có text layer | `EXTRACTION_FAILURE`, không consent web |
| 10 | Correction | User từ chối web | Local limited answer, log denied |

### Bốn đường đi demo

- Happy: PDF → hỏi đúng trang → local answer → click citation.
- Low-confidence: local partial → xem phần còn thiếu → consent → web answer tách nguồn.
- Failure: scan/index lỗi → thông báo tài liệu, không biến thành out-of-scope.
- Correction: từ chối consent hoặc sửa câu hỏi/selected text và chạy lại local.

## 7. Quality bar

Đây là bar kỹ thuật từ tài liệu; cần chốt commit theo lịch hackathon trước khi đo:

- Cross-course leakage: **0%**.
- Web Search không consent: **0 lần**.
- Citation local/web chính xác: **≥90%**.
- Deep Dive tách local/web: **100%**.
- Golden set: **≥20 case**, chạy đủ không bỏ case fail.

Chạy `pytest -q` cho invariant và `python -m scripts.run_eval` cho golden set.

## 8. Kiến trúc triển khai

| Yêu cầu `req/imple.md` | Hiện thực |
|---|---|
| PDF/source/page/version xuyên pipeline | SQLite document/page/chunk schemas |
| PDF text extraction | PyMuPDF text layer, PyPDF fallback; không dùng OCR model |
| Extraction quality gate | content ratio + confidence + affected pages |
| Structure-aware chunks | page/heading/sentence windows, target 420/max 520, overlap 60 |
| Dense + sparse | OpenRouter embedding + BM25 + accent-aware lexical n-gram; sparse fallback |
| Page-aware retrieval | document/page/selected-text score boosts |
| Session context | câu hỏi gần nhất cùng user/session/course cho follow-up |
| Crawled web RAG | kho source/chunk riêng; URL/content/version/date/authority; không fetch mạng |
| Grounded prompt | evidence ID bất biến, tách PDF/web crawl, chống instruction trong evidence |
| Confidence formula | đủ 7 thành phần theo §16 |
| Consent state machine | request/user/query + search-plan hash/TTL; atomic run state và cached terminal response |
| Controlled Web Search | query redaction; OpenRouter `openrouter:web_search`/Exa đúng 1 lượt; kill switch/quota |
| Optional page fetch | ScrapingBee chỉ nhận candidate URL đã qua policy; kiểm DNS/final URL/content, cost và fallback |
| Web evidence synthesis | hai pass: server-tool retrieval → validated `Wn` evidence → GPT-4o mini no-tool synthesis |
| Citation validation | page tồn tại; HTTPS/public-host/domain policy; excerpt/evidence-ID claim binding |
| Observability | audit + `web_search_runs` + metrics + status endpoint |

## 9. Giới hạn và nâng cấp

- Theo phạm vi hiện tại, hệ thống chỉ lấy text layer bằng thư viện. Trang ảnh/rỗng
  được đánh `NO_TEXT_LAYER`, không giả OCR và không gửi ảnh sang model.
- Dense embedding được triển khai qua OpenRouter và lưu theo version; khi thiếu key
  hoặc provider lỗi, hệ thống dùng sparse fallback. Production vẫn nên thay SQLite
  scan bằng PostgreSQL/Qdrant/pgvector và reranker chuyên dụng.
- Auth demo dùng `X-User-Id`; production phải nối SSO + enrollment service.
- Backend Live Web Search đã triển khai theo
  [`docs/web-search-flow.md`](docs/web-search-flow.md), gồm optional ScrapingBee
  fetch cho từng live request sau consent. Crawler định kỳ để đưa nội dung vào shared
  RAG và frontend VLearn vẫn ở pha sau.
- Claim/evidence hiện được kiểm tra bằng ID và cấu trúc đoạn; production cần semantic
  verifier độc lập, SSO/enrollment, admin RBAC và retention policy.
