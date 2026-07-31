# Reflection cá nhân — Trần Anh Quân

- **Mã học viên:** 2A202501997
- **Vai trò:** Evidence, khảo sát, phân tích impact và spec

## Phần tôi phụ trách

Tôi phụ trách xác định vấn đề từ chatlog VLearn, xây phương pháp mining, tổng hợp các tín hiệu định lượng và đưa bằng chứng vào phần User & Job, Impact và quyết định chọn trong `spec.md`. Tôi cũng chịu trách nhiệm giữ ranh giới rõ giữa dữ liệu thật, dữ liệu do AI gợi ý nhãn và dữ liệu khảo sát giả. 

## AI đã hỗ trợ tôi như thế nào

AI hỗ trợ đề xuất taxonomy cho chatlog, gợi ý các trường cần kiểm tra, phát hiện nhãn có khả năng mâu thuẫn và tổng hợp bản nháp bảng impact. Tôi không xem kết quả AI là kết luận cuối cùng: số liệu phải truy ngược được về CSV, quote phải đối chiếu với nguồn và các nhãn quan trọng cần người trong nhóm xác nhận.

## Failure tôi học được

Failure đáng chú ý là lựa chọn Source Router chỉ xuất hiện trong khoảng 12/200 turn của mẫu AI-review, trong khi Retrieval Failure xuất hiện 39/200 turn. Nếu chỉ nhìn vào ý tưởng muốn xây, nhóm rất dễ tuyên bố sai rằng Source Router là pain phổ biến nhất. Bảng impact sau đó được sửa để thừa nhận Retrieval Repair phổ biến hơn và giải thích rằng Source Router được chọn vì cost-of-error, khả năng demo quyết định AI trung tâm và phạm vi có thể build trong hackathon.

## Bài học

Tôi học được rằng evidence không chỉ là có nhiều con số. Mỗi con số phải có phương pháp đếm, trạng thái xác minh và giới hạn sử dụng. Một kết luận trung thực nhưng khiêm tốn có giá trị hơn một kết luận mạnh được dựng trên nhãn chưa kiểm chứng. Trước khi nộp, tôi cần cùng một thành viên khác hoàn thành bước duyệt độc lập và cập nhật lại spec nếu số liệu thay đổi.


