# Tổng hợp validation người thật

Trạng thái: **đang thực hiện — 3/5 người**. Hai người Hùng và Đức là willing users đã khai trong `spec.md`. Nội dung dưới đây chỉ tổng hợp phản hồi đã được cung cấp; chưa có log quan sát thao tác hoặc task cụ thể cho ba phiên này.

## Kết quả tạm thời

| Tín hiệu | Số người | Bằng chứng |
|---|---:|---|
| Phản ánh tốc độ trả lời chưa tốt | 2/3 | Đức: “Trả lời chậm”; Nguyễn Mạnh Hiệp: “Tốc độ phản hồi” |
| Phản ánh giao diện khó nhìn | 1/3 | Hùng: “Giao diện hơi khó nhìn” |
| Cho rằng kết quả đáng tin vì có nguồn/citation | 3/3 | Cả ba người đều nhắc đến nguồn chính thống, nguồn hoặc trích dẫn |
| Trả lời rằng sẽ sử dụng sản phẩm | 3/3 | Cả ba trả lời “Có” ở câu hỏi thứ ba |

## Chủ đề lặp nhiều nhất

Tốc độ phản hồi là vấn đề được nhắc lại nhiều nhất, xuất hiện ở 2/3 người. Đây là ứng viên ưu tiên sửa trước demo. Giao diện khó nhìn xuất hiện ở 1/3 người và cần được kiểm tra lại với hai người thử còn lại để xác định phần cụ thể gây khó nhìn.

## Quyết định tạm thời

1. **Đã sửa:** tách gửi chat thành hai lượt để tin nhắn người dùng xuất hiện ngay trước khi gọi router/Search API; thêm trạng thái “Đang đọc slide và kiểm tra nguồn”; cache trang PDF. Kiểm thử giao diện ghi nhận tin nhắn và trạng thái xuất hiện sau khoảng 0,3 giây.
2. **Cần làm rõ:** hỏi lại Hùng phần nào của giao diện khó nhìn — cỡ chữ, màu sắc, bố cục, badge nguồn hay citation.
3. **Giữ nguyên có lý do:** tiếp tục hiển thị nguồn/citation rõ ràng vì cả 3/3 người cho biết đây là lý do khiến họ tin kết quả.

## Việc còn thiếu để đạt yêu cầu CP5

- Test thêm 2 người ngoài nhóm.
- Cho ít nhất 2 người thử lại tốc độ cảm nhận sau thay đổi để xác nhận vấn đề đã giảm.
- Bổ sung task cụ thể và quan sát hành vi cho cả năm phiên.
- Đánh giá severity sau khi biết vấn đề có chặn hoàn thành task hay không.
- Ghi thay đổi thực sự đã triển khai vào changelog của `spec.md`.
- Chọn ít nhất hai quote nguyên văn có tên/vai để đưa vào slide số 5.
