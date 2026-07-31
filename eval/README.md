# Evaluation

- `golden_set.json`: 20 case có **một status kỳ vọng duy nhất**, flow kỳ vọng và trang
  citation kỳ vọng; phủ normal, source truth, ambiguity, authority, domain, selected
  text và rare cases.
- Chạy `python -m scripts.run_eval` sau khi seed PDF.
- Runner ghi đầy đủ từng case vào `latest_results.json`, kèm thời điểm, model, prompt,
  document hash và bốn chiều: scope, flow, citation page, no-web-without-consent.
- Citation local chỉ pass khi đúng cả `document_id` và số trang.
- Các invariant cho kho `web_crawl` nằm trong `tests/test_crawled_rag.py`. Contract
  Live Web Search (consent, redaction, source policy, exactly-one search, two-pass
  synthesis, provider failure và persistence) nằm trong
  `tests/test_web_search_flow.py` và `tests/test_consent.py`. Contract ScrapingBee
  (SSRF/DNS, final URL, content type/size, cost, optional-vs-required fallback và
  không rò dữ liệu local) nằm trong `tests/test_scrapingbee_service.py` cùng test
  integration tương ứng.
- Golden set này cố ý không gọi Internet. Chỉ chạy live canary khi có API key và
  budget riêng; không trộn kết quả web biến động vào điểm local ổn định.
- Kết quả thấp vẫn phải giữ nguyên và phân tích; không mở rộng accepted status để làm
  đẹp tỷ lệ.
- Với nộp hackathon, thay/đánh dấu ít nhất 10 case bằng mã hội thoại thật theo quy định
  bảo mật; không dán nguyên chatlog dài vào repo.
