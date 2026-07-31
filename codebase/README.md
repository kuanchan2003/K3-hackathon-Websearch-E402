# VLearn Source-Aware Tutor — Streamlit Prototype

Prototype CP2 gồm slide mẫu bên trái và AI Tutor bên phải.

## Tính năng

- Điều hướng ba slide mẫu về Transformer.
- Bôi đen trực tiếp nội dung trên slide và gửi làm context cho chat.
- Nhập câu hỏi mà không cần chọn đoạn.
- Mô phỏng bốn route: `SLIDE_ONLY`, `SLIDE_PLUS_WEB`, `CLARIFY`, `SAFE_FALLBACK`.
- Hiển thị badge nguồn, lý do chọn route và citation mẫu.
- Nếu có `OPENAI_API_KEY` trong `.env` ở thư mục gốc, `gpt-4o-mini` quyết định route và trả lời từ slide.
- Route cần Internet dùng Responses API `web_search` với `gpt-4.1-mini` mặc định; có thể đổi qua `OPENAI_WEB_SEARCH_MODEL`.
- Câu trả lời web chỉ được hiển thị khi API trả về ít nhất một URL citation thật.
- Nếu chưa có key hoặc lời gọi lỗi, ứng dụng chuyển sang mô phỏng và ghi nhãn rõ.
- Hai đến sáu lượt chat gần nhất được đưa vào quyết định route để xử lý câu hỏi follow-up.
- Submission trùng trong vòng 5 giây bị chặn để tránh Streamlit rerun tạo nhiều câu trả lời.

## Chạy

```powershell
$env:UV_CACHE_DIR = "..\.uv-cache"
python -m uv run streamlit run main.py
```

Mở `http://localhost:8501`.

## Phần thật và phần mock

- Thật: giao diện, chọn văn bản, lịch sử chat, router rule-based, khả năng gọi model.
- Mock: slide, nguồn web, retrieval từ kho học liệu và chuyển TA.

Không dùng dữ liệu trong `mock-data/` làm evidence hoặc validation thật.
