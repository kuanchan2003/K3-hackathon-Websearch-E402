# VLearn Source-Aware Tutor — Streamlit Prototype

Prototype gồm học liệu PDF thật bên trái và AI Tutor bên phải.

## Tính năng

- Chọn giữa hai deck PDF thật trong `data/vlearn-pack/slides/`, tổng cộng 58 trang.
- Điều hướng trang, nhập số trang và render trang hiện tại từ PDF với cache.
- Bôi đen trực tiếp lớp văn bản trên slide PDF và gửi làm context cho chat.
- Nhập câu hỏi mà không cần chọn đoạn.
- Mô phỏng bốn route: `SLIDE_ONLY`, `SLIDE_PLUS_WEB`, `CLARIFY`, `SAFE_FALLBACK`.
- Hiển thị badge nguồn, lý do chọn route và citation mẫu.
- Nếu có `OPENAI_API_KEY` trong `.env` ở thư mục gốc, `gpt-4o-mini` quyết định route và trả lời từ slide.
- Route cần Internet dùng Responses API `web_search` với `gpt-4.1-mini` mặc định; có thể đổi qua `OPENAI_WEB_SEARCH_MODEL`.
- Câu trả lời web chỉ được hiển thị khi API trả về ít nhất một URL citation thật.
- Nếu chưa có key hoặc lời gọi lỗi, ứng dụng chuyển sang mô phỏng và ghi nhãn rõ.
- Hai đến sáu lượt chat gần nhất được đưa vào quyết định route để xử lý câu hỏi follow-up.
- Submission trùng trong vòng 5 giây bị chặn để tránh Streamlit rerun tạo nhiều câu trả lời.
- Tin nhắn người dùng được đưa vào chat ngay; lời gọi AI chạy ở lượt kế tiếp với trạng thái “Đang đọc slide và kiểm tra nguồn”.

## Chạy

```powershell
$env:UV_CACHE_DIR = "..\.uv-cache"
python -m uv run streamlit run main.py
```

Mở `http://localhost:8501`.

## Phần thật và phần mock

- Thật: giao diện, đọc/render hai PDF, chọn văn bản, context trang hiện tại, lịch sử chat, router và khả năng gọi model/Search API.
- Mock: đăng nhập VLearn, retrieval ngữ nghĩa trên toàn bộ kho học liệu và chuyển ticket thật sang TA.

Không dùng dữ liệu trong `mock-data/` làm evidence hoặc validation thật.
