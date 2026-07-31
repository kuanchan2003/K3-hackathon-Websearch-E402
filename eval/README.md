# Evaluation

- `golden_set.json`: 20 case có **một status kỳ vọng duy nhất**, flow kỳ vọng và trang
  citation kỳ vọng; phủ normal, source truth, ambiguity, authority, domain, selected
  text và rare cases.
- Chạy `python -m scripts.run_eval` sau khi seed PDF.
- Runner ghi đầy đủ từng case vào `latest_results.json`, kèm thời điểm, model, prompt,
  document hash và bốn chiều: scope, flow, citation page, no-web-without-consent.
- Citation local chỉ pass khi đúng cả `document_id` và số trang.
- Các invariant cho kho `web_crawl`, prompt injection, citation ID và “không gọi mạng”
  nằm trong `tests/test_crawled_rag.py`; live Web Search chưa thuộc pha này.
- Kết quả thấp vẫn phải giữ nguyên và phân tích; không mở rộng accepted status để làm
  đẹp tỷ lệ.
- Với nộp hackathon, thay/đánh dấu ít nhất 10 case bằng mã hội thoại thật theo quy định
  bảo mật; không dán nguyên chatlog dài vào repo.
