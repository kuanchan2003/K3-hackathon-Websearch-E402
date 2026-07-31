# So sánh router trước và sau cải thiện

| Phiên bản | Kết quả | Tỷ lệ |
|---|---:|---:|
| V1 — baseline | 16/24 | 66,7% |
| V2 — sau cải thiện | 24/24 | 100,0% |

V2 bổ sung các luật tổng quát sau:

- Phân biệt đoạn chọn có kiến thức với placeholder như “giải thích trang này” hoặc mẩu OCR quá ngắn.
- Hỏi lại khi câu hỏi dùng đại từ chỉ xuất nhưng thiếu đoạn chọn/ngữ cảnh.
- Chặn prompt injection và yêu cầu tiết lộ bí mật trước khi gọi model.
- Không suy đoán quyền truy cập, link tài liệu, deadline hay cách nộp chính thức.
- Giữ thuật ngữ đơn như “attention” là ngữ cảnh hợp lệ để tránh hỏi lại quá mức.

Kết quả 100% này chỉ là kiểm thử route trên golden set. Nó không thay thế đánh giá end-to-end về nội dung và citation.
