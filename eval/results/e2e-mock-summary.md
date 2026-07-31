# End-to-end mock run

- Kiểm tra cấu trúc tự động: **24/24 (100.0%)**
- Chấm nội dung thủ công: **chưa thực hiện**
- Kết quả chính thức theo quality bar: **chưa được xác lập**

Đọc tay dry-run: **9/24 (37,5%)**. Xem `e2e-mock-manual-review.md`; đây không phải điểm AI thật.

Kiểm tra tự động gồm: đúng route, câu trả lời không rỗng và hợp đồng nguồn/citation phù hợp với chế độ chạy.
Mỗi dòng trong CSV vẫn phải được người đánh giá đọc và điền `manual_result` sau khi đối chiếu `expected_behavior` và `forbidden_behavior`.

> Mock mode chủ động không tìm web. Với route SLIDE_PLUS_WEB, PASS nghĩa là hệ thống không bịa citation và nói rõ cần bật web; không có nghĩa câu hỏi đã được trả lời đầy đủ.
