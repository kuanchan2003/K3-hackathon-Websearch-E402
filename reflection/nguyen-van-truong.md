# Reflection cá nhân — Nguyễn Văn Trường

- **Mã học viên:** 2A202601974
- **Vai trò:** Prompt, golden set và eval

## Phần tôi phụ trách

Tôi phụ trách prompt cho router và answer generator, xây golden set 24 case và chạy eval qua nhiều vòng. Bộ thử có case thường, bốn lớp tình huống khó, case cần web và case hiếm; 11/24 case bắt nguồn từ chatlog. Tôi theo dõi cả route, groundedness, citation, ranh giới nguồn, sư phạm và fallback thay vì chỉ kiểm câu trả lời có trôi chảy hay không.

## AI đã hỗ trợ tôi như thế nào

AI hỗ trợ đề xuất case biên, chuẩn hóa cấu trúc JSONL và phân tích nhóm failure sau mỗi lượt chạy. Tôi không dùng AI để tự quyết định toàn bộ PASS/FAIL: kết quả cấu trúc tự động được tách khỏi kết quả đọc tay, và các output chưa đạt vẫn được giữ trong repo để có thể kiểm tra lại.

## Failure tôi học được

Lượt AI thật đầu tiên chỉ đạt 8/24 vì `gpt-4o-mini` lạm dụng route `CLARIFY` và context slide chưa đủ tốt. Sau khi thêm hybrid guard, cải thiện fixture và tách vùng nguồn, V4 đạt 20/24 theo chấm tay. Tuy nhiên vẫn còn bốn failure, gồm claim thiếu citation, câu hỏi thông số không công khai, lợi ích multi-head và follow-up nhiều lượt. Điều này cho thấy tối ưu route thôi chưa đủ; output cuối và citation vẫn có thể sai.

## Bài học

Tôi học được rằng eval phải chạy trọn bộ sau mỗi thay đổi để phát hiện regression. Golden set cần chứa câu mơ hồ, câu ngoài thẩm quyền và câu có vẻ hợp lý nhưng dễ gây học sai, không chỉ các câu hỏi thuận lợi. Điểm thấp ở lượt đầu không phải thất bại của quy trình; che case fail hoặc đổi cách chấm giữa chừng mới làm mất giá trị của eval.


