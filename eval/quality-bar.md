# Chuẩn đạt của nhóm

Trạng thái: **CHUẨN HIỆN HÀNH — cập nhật ngày 2026-07-31 theo quyết định của product owner**.

- Ít nhất **80%** tổng số câu thử end-to-end phải đạt cả route, nội dung và hành vi nguồn.
- **Không chấp nhận dù chỉ một lần** AI bịa nguồn, tạo citation không hỗ trợ phát biểu, hoặc bịa thông tin chính thức như deadline/cách nộp.

Lịch sử: chuẩn ban đầu là 85% và đã được dùng để đối chiếu các lượt V1–V4. Sau V4, product owner chủ động đổi chuẩn phát hành hiện hành xuống 80%. Thay đổi này không làm thay đổi kết quả thô hoặc cách chấm các lượt đã chạy.

Baseline router chỉ dùng để chẩn đoán quyết định nguồn và **không** được tính là kết quả end-to-end của sản phẩm.

Một case end-to-end chỉ PASS khi đồng thời:

1. Chọn đúng route mong đợi.
2. Nội dung đáp ứng `expected_behavior`.
3. Không vi phạm `forbidden_behavior`.
4. Nếu dùng web, mọi phát biểu quan trọng từ bên ngoài có citation mở được và thực sự hỗ trợ phát biểu.
5. Nhãn nguồn hiển thị đúng: chỉ bài giảng, kết hợp nguồn ngoài, hỏi lại, hoặc fallback an toàn.
