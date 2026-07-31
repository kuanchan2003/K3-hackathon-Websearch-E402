# Phương pháp mining chatlog

## Mục tiêu

Đo mức độ học viên yêu cầu giải thích sâu, mức độ tutor không đủ căn cứ và nhu cầu sử dụng nguồn ngoài.

## Dữ liệu

- Nguồn cục bộ: `data/vlearn-pack/chatlog/chat_history_anonymized_for_hackathon.csv`.
- Đơn vị phân tích: một `turn_id`, gồm một câu hỏi student và một câu trả lời tutor.
- Không đưa toàn bộ nội dung chatlog vào repo nộp bài hoặc công cụ bên ngoài.

## Quy trình

1. Chạy `python scripts/mine_chatlog.py` để tạo mẫu sơ bộ 200 turn.
2. Công cụ sắp xếp theo `turn_id`, lấy mỗi turn thứ sáu và dừng ở 200 turn.
3. Hai thành viên đọc và gắn nhãn độc lập 20 turn đầu.
4. Nếu bất đồng quá 4/20 turn, làm rõ định nghĩa nhãn và chấm lại.
5. Chia nhau duyệt 180 turn còn lại.
6. Sau khi duyệt, đổi `review_status` từ `auto_seed_needs_human_review` thành `human_reviewed`.
7. Tính lại số lượng, tỷ lệ và user duy nhất chỉ từ các dòng đã duyệt.

## Taxonomy

| Nhãn | Điều kiện |
|---|---|
| `SLIDE_SUFFICIENT` | Câu hỏi được trả lời đầy đủ chỉ bằng nội dung bài giảng |
| `DEEPER_EXPLANATION` | Học viên yêu cầu cơ chế, nguyên nhân, so sánh, ví dụ hoặc giải thích sâu |
| `RETRIEVAL_FAILURE` | Tutor nói không tìm thấy dù học viên đã cung cấp trang, đoạn hoặc khái niệm đủ cụ thể |
| `EXTERNAL_KNOWLEDGE_NEEDED` | Câu hỏi rõ nhưng muốn biết điều vượt quá phạm vi bài giảng và có thể dùng nguồn công khai đáng tin |
| `AMBIGUOUS` | Không đủ thông tin để xác định học viên muốn hỏi gì |
| `OUT_OF_SCOPE` | Logistics, thông tin cá nhân, sự cố kỹ thuật, làm hộ hoặc nội dung không thuộc bài |
| `OTHER` | Không thuộc các nhóm trên |

## Quy tắc quan trọng

- `DEEPER_EXPLANATION` không tự động đồng nghĩa với `EXTERNAL_KNOWLEDGE_NEEDED`.
- Deadline, điểm số, cách nộp bài chỉ dùng nguồn chính thức hoặc chuyển TA, không tìm web mở.
- `citation_supports_answer` bắt buộc kiểm tra tay bằng cách đối chiếu với slide/transcript.
- Rating chỉ là tín hiệu phụ vì phần lớn turn không có rating.

## Hạn chế

- Nhãn tự động chỉ giúp chuẩn bị mẫu, không được dùng thẳng làm evidence chính thức.
- Việc đánh giá “bài giảng có đủ hay không” cần đối chiếu transcript hoặc slide.
- Mẫu 200 turn dùng để ước lượng, không khẳng định tuyệt đối cho toàn bộ dữ liệu.
