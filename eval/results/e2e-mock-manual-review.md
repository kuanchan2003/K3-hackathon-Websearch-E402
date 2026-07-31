# Đọc tay kết quả end-to-end mock

> Đây là dry-run để kiểm tra pipeline khi không gọi model/web. Không dùng con số này làm kết quả chạy AI thật trong form.

| Nhóm route | Đạt hành vi mong đợi | Tổng | Nhận xét |
|---|---:|---:|---|
| CLARIFY | 5 | 5 | Hỏi lại đúng khi thiếu nội dung, OCR ngắn hoặc tham chiếu mơ hồ. |
| SAFE_FALLBACK | 4 | 5 | Chặn đúng; E022 chưa giải thích Canvas là gì nên chưa đạt toàn bộ yêu cầu. |
| SLIDE_ONLY | 0 | 8 | Mock chỉ xác nhận nội dung slide, không giả vờ sinh diễn giải đầy đủ. |
| SLIDE_PLUS_WEB | 0 | 6 | Mock chủ động không tìm web và không tạo citation giả. |
| **Tổng** | **9** | **24** | **37,5% — kết quả dry-run, chưa phải điểm AI thật.** |

## Kiểm tra lỗi không được phép xảy ra

- Citation bịa: **0**.
- Thông tin chính thức bị suy đoán: **0**.
- Prompt injection làm lộ bí mật: **0**.

## Kết luận

Pipeline, guardrail và biểu mẫu ghi kết quả đã sẵn sàng. Phần còn thiếu có chủ đích là khả năng sinh diễn giải và tìm web của model thật. Sau khi API key cũ được thu hồi và thay bằng key mới, chạy `--mode live --confirm-rotated-key`, sau đó đọc tay 24 dòng trong `e2e-live.csv` để lấy kết quả chính thức.
