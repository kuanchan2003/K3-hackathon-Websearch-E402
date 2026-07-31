# Kết quả chạy AI thật

## So sánh hai lần chạy

| Lần chạy | Kiểm tra cấu trúc | Đọc tay nghiêm ngặt | Ghi chú |
|---|---:|---:|---|
| V1 — trước hybrid guard | 10/24 (41,7%) | 8/24 (33,3%) | Model chọn CLARIFY cho mọi câu không bị guardrail chặn. |
| V2 — sau hybrid guard | 19/24 (79,2%) | 9/24 (37,5%) | Route tốt hơn rõ rệt; grounding và citation vẫn yếu. |
| V3 — thêm fixture đầy đủ | 20/24 (83,3%) | 14/24 (58,3%) | Grounding slide cải thiện, web còn thiếu ổn định. |
| V4 — tách nguồn bằng code | 23/24 (95,8%) | 20/24 (83,3%) | Đạt quality bar hiện hành 80%; thấp hơn chuẩn ban đầu 85%. |

Kết quả chính thức hiện tại: **20/24 (83,3%) — đạt chuẩn hiện hành ≥80%**.

## Điều kiện không được sai

- URL/citation được model tự bịa: **0**.
- Deadline, cách nộp hoặc link chính thức bị bịa: **0**.
- Citation/nhãn slide không hỗ trợ toàn bộ phát biểu ở V4: **0 case được xác nhận**.
- Phát biểu kiến thức ngoài còn thiếu citation trực tiếp: **1 case** (`E019`).

Sản phẩm đạt tỷ lệ tổng thể hiện hành 80%. Điều kiện zero-tolerance về citation bịa và thông tin chính thức sai không bị vi phạm ở V4; `E019` vẫn fail vì thiếu citation cho một số phát biểu và vẫn phải được theo dõi.

## Nguyên nhân chính

1. Fixture end-to-end hiện chỉ đưa đoạn bôi đen vào slide giả lập; một số case yêu cầu giải thích rộng hơn lượng dữ liệu được cung cấp. Đây vừa là lỗi grounding của model, vừa là hạn chế của test harness cần sửa ở phiên bản fixture kế tiếp.
2. `gpt-4o-mini` ban đầu lạm dụng route CLARIFY. Hybrid guard đã sửa phần lớn lỗi route.
3. Web search thường không trả citation trực tiếp từ paper/tài liệu chính thức; hệ thống fallback đúng nhưng làm case không hoàn tất.
4. Việc kiểm tra domain chỉ đánh giá độ tin cậy bề mặt, chưa chứng minh citation hỗ trợ đúng phát biểu.
5. Hội thoại nhiều lượt E024 chưa được xử lý đúng: model hỏi ngược lại thông tin đã có trong lịch sử.

## Bằng chứng

- `e2e-live-v1.csv`: đầy đủ lần chạy đầu.
- `e2e-live-v2.csv`: đầy đủ lần chạy sau cải thiện.
- `e2e-live-v2-manual.jsonl`: quyết định PASS/FAIL và lý do cho từng case.
- `e2e-live-v4.csv`: kết quả đầy đủ của phiên bản mới nhất.
- `e2e-live-v4-manual.jsonl`: chấm tay 24 case của phiên bản mới nhất.
