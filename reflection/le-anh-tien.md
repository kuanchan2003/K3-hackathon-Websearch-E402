# Reflection cá nhân — Lê Anh Tiến

- **Mã học viên:** 2A202601145
- **Vai trò:** Search API và xử lý nguồn

## Phần tôi phụ trách

Tôi phụ trách nhánh `SLIDE_PLUS_WEB`: gọi Search API khi bài giảng có liên quan nhưng chưa đủ để trả lời sâu, ưu tiên nguồn chính thức hoặc nguồn gốc có độ tin cậy cao, tách nội dung bài giảng khỏi phần mở rộng và chỉ cho phép hiển thị kết quả web khi có URL citation. Tôi cũng tham gia xây source policy và citation gate để hệ thống fallback an toàn khi nguồn không đáp ứng yêu cầu.

## AI đã hỗ trợ tôi như thế nào

AI hỗ trợ viết bản nháp truy vấn tìm kiếm, chuẩn hóa output từ API và đề xuất cách phân tách claim theo nguồn. Tôi vẫn phải kiểm tra URL, nội dung được citation hỗ trợ và trường hợp nguồn ngoài mâu thuẫn với slide. Nội dung từ web được xem là dữ liệu không tin cậy, không được phép thay đổi instruction của hệ thống.

## Failure tôi học được

Ở lượt V4, case E019 vẫn fail vì câu trả lời có một số phát biểu mở rộng nhưng citation chưa hỗ trợ đầy đủ từng claim. Điều này cho thấy “có đường link” không đồng nghĩa với “có citation đúng”. Một nguồn đáng tin vẫn có thể không chứa đúng nội dung được AI khẳng định, và citation đặt cuối câu trả lời có thể khiến người dùng tin quá mức.

## Bài học

Tôi học được rằng chất lượng tìm kiếm phải được đánh giá ở cấp claim, không chỉ ở cấp trang web hoặc domain. Pipeline tốt cần quyết định khi nào nên tìm, chọn đúng loại nguồn, kiểm tra nguồn có hỗ trợ phát biểu và loại bỏ phần không đủ căn cứ. Khi không tìm được nguồn phù hợp, fallback rõ ràng an toàn hơn một câu trả lời trôi chảy nhưng không kiểm chứng được.

