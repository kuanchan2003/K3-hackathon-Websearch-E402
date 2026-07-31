# Báo cáo kiểm thử live E2E — 2026-07-31

## Phạm vi

- Hai PDF thật:
  - `data/vlearn-pack/slides/d1-slide-hackathon.pdf`
  - `data/vlearn-pack/slides/d2-slide-hackathon.pdf`
- Sinh câu trả lời bằng `openai/gpt-4o-mini` qua OpenRouter.
- Dense embedding bằng `openai/text-embedding-3-small`.
- Live search bằng OpenRouter server tool/Exa.
- Crawl main content bằng ScrapingBee sau khi người dùng cấp consent.
- API key được đọc từ `.env`; báo cáo không lưu hoặc in giá trị key.
- Canary ban đầu chỉ bật web search trong process test và giới hạn domain ở
  `openrouter.ai`. Sau khi E2E đạt `SUCCEEDED`, `.env` cục bộ được bật
  `WEB_SEARCH_ENABLED=true` để backend hiển thị consent option theo yêu cầu;
  `.env.example` vẫn mặc định tắt.

## Ingestion PDF

| File | Loại | Trích xuất | Trang | Chunk | Quality | Trạng thái |
|---|---|---|---:|---:|---:|---|
| `d1-slide-hackathon.pdf` | `TEXT_PDF` | `pymupdf_text` | 29 | 29 | 0.9706 | `ACTIVE` |
| `d2-slide-hackathon.pdf` | `TEXT_PDF` | `pymupdf_text` | 29 | 29 | 0.9907 | `ACTIVE` |

## Hỏi đáp local

### Case 1 — Day 1

Câu hỏi:

> Theo slide Day 1, LLM là gì, cơ chế học nền tảng ra sao, và chatbot khác
> LLM ở điểm nào?

Kết quả:

- `status=answered`
- `scope_status=LOCAL_ANSWERABLE`
- `answer_mode=local_pdf_only`
- `ai_mode=openrouter:openai/gpt-4o-mini`
- Retrieval: `dense_and_sparse`, top score `0.7751`
- Citation chính: Day 1 trang 10; thông tin post-training bổ sung ở trang 18.
- Nội dung trả lời đúng trọng tâm: LLM là mô hình nền dựa trên Transformer,
  pre-training bằng dự đoán token tiếp theo; chatbot là lớp sản phẩm bao quanh LLM.

### Case 2 — Day 2

Câu hỏi:

> Problem Statement cho hệ thống AI gồm 6 yếu tố bài toán cốt lõi và 3 yếu tố
> quyết định AI nào?

Kết quả:

- `status=answered`
- `scope_status=LOCAL_ANSWERABLE`
- `answer_mode=local_pdf_only`
- `ai_mode=openrouter:openai/gpt-4o-mini`
- Retrieval: `dense_and_sparse`, top score `0.9263`
- Citation: Day 2 trang 27.
- Trả đúng sáu yếu tố `Actor`, `Workflow`, `Bottleneck`, `Impact`,
  `Success Metric`, `Boundary`; và ba quyết định gồm điểm AI can thiệp,
  mức `Rule/Workflow/Agent`, rủi ro + HITL.

## Câu hỏi ngoài slide và consent

Câu hỏi:

> Tại thời điểm hiện tại, `openai/gpt-4o-mini` trên OpenRouter có giá
> input/output, context window và trạng thái hỗ trợ thế nào?

Trước consent:

- `status=consent_required`
- `scope_status=OUT_OF_SCOPE`
- Không có citation web và chưa chạy outbound web search.
- Preview nêu rõ dữ liệu được chia sẻ, giới hạn một search, tối đa hai URL
  ScrapingBee và các dữ liệu bị loại trừ: PDF chunk, selected text, lịch sử và
  local answer.

Sau consent:

- `status=answered`
- `answer_mode=web_only`
- `ai_mode=openrouter_web:openai/gpt-4o-mini`
- Trả lời: giá niêm yết `$0.15`/triệu input token và `$0.60`/triệu output
  token; context `128K` token; hỗ trợ text/image input và text output.
- Không khẳng định “mới nhất” vì các trang nguồn không có ngày xuất bản.
- Nguồn:
  - [OpenRouter pricing](https://openrouter.ai/openai/gpt-4o-mini/pricing)
  - [OpenRouter model page](https://openrouter.ai/openai/gpt-4o-mini)
  - [OpenRouter performance](https://openrouter.ai/openai/gpt-4o-mini/performance)

Metadata run:

| Chỉ số | Giá trị |
|---|---:|
| OpenRouter web tool calls | 1 |
| Search results/citations | 3 / 3 |
| ScrapingBee attempts/success | 2 / 2 |
| ScrapingBee credits | 2 |
| Input/output tokens | 2,909 / 317 |
| Latency | 14,974 ms |
| Run status | `SUCCEEDED` |

Replay cùng consent trả đúng terminal payload đã cache, run metadata không đổi và
số fetch attempt vẫn là `2`; không phát sinh thêm ScrapingBee request.

## Sai lệch live đã phát hiện và sửa

1. OpenRouter beta trả usage ở `server_tool_use_details`, trong khi tài liệu còn
   dùng `server_tool_use`. Parser hỗ trợ cả hai schema và vẫn bắt buộc đúng một
   web search.
2. Thêm `tool_choice=required` để GPT-4o mini bắt buộc dùng server tool ở pass
   retrieval.
3. ScrapingBee `return_page_markdown=true` có thể trả body Markdown nhưng transport
   MIME là `application/json`. Service chỉ chấp nhận quirk này khi target MIME vẫn
   là HTML/text, body là UTF-8 text và không parse được thành JSON thật.
4. Validator citation hiện gom soft-wrapped Markdown, chỉ chấp nhận ba heading cố
   định, bắt citation cluster ở cuối claim, chặn ID/link giả và loại claim freshness
   không có nguồn ngày.
5. Nếu draft đầu không đạt policy, hệ thống cho phép tối đa một synthesis repair;
   search vẫn chỉ chạy đúng một lần.
6. Run thất bại cũng persist tool calls, tokens, result/fetch/credit metadata thay
   vì ghi sai toàn bộ về `0`.

## Regression

```text
python -m pytest -q --basetemp=tmp/pytest-full-summary-final -p no:cacheprovider
166 passed in 143.58s
```

## Re-validation tóm tắt slide local

- `d1-slide-hackathon.pdf`, trang 10, câu `Tóm tắt slide này`:
  `answered`, `LOCAL_ANSWERABLE`, `direct_page`, confidence `1.0`,
  model `openrouter:openai/gpt-4o-mini`, citation đúng trang 10.
- `d2-slide-hackathon.pdf`, trang 27, câu `Tóm tắt trang này giúp tôi`:
  `answered`, `LOCAL_ANSWERABLE`, `direct_page`, confidence `1.0`,
  model `openrouter:openai/gpt-4o-mini`, citation đúng trang 27.
- Cả hai lượt đều là `local_pdf_only` và không tạo `web_search_plan`.

Các thư mục, database, report JSON và ảnh render tạm của E2E đã được xóa sau khi
xác minh.
