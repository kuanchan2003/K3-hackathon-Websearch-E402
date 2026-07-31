# Tự kiểm CP4 — Chốt tiến độ

Ngày kiểm: 2026-07-30.

| Yêu cầu theo guide/rubric | Trạng thái | Bằng chứng hoặc việc còn thiếu |
|---|---|---|
| Spec đủ §1–§9 | Đạt một phần | Đã đủ cấu trúc; còn thiếu tên nhóm, zone, tên người phụ trách và evidence review thủ công. |
| Evidence chuẩn A/B có log | Chưa đạt | Có phương pháp, nhãn tự động và quote; cần hai người duyệt độc lập mẫu chatlog. Survey giả không được tính. |
| Bảng impact ≥3 ứng viên + ứng viên loại | Đạt một phần | Đã có 3 ứng viên và lý do loại; số tần suất chính thức còn chờ duyệt tay. |
| Nghiên cứu 2–3 sản phẩm tương tự | Đạt desk research | Đã đối chiếu NotebookLM, ChatGPT Study Mode và Khanmigo bằng tài liệu chính thức; dùng thử trực tiếp vẫn là việc nên làm trước CP5. |
| Bốn lớp chỗ khó + ≥8 kịch bản | Đạt | `spec.md` §5 có 10 kịch bản phủ đủ bốn lớp. |
| ≥4 nguyên tắc HAX/PAIR có vị trí áp dụng | Đạt | `spec.md` §4b có 8 nguyên tắc gắn với thành phần giao diện/hành vi. |
| Golden set và lượt đo đầu | Đạt | 24 case, 11 case từ chatlog; AI thật V1 8/24, giữ đủ PASS/FAIL. |
| Quality bar bằng số | Đạt có changelog | Chuẩn ban đầu 85%; product owner cập nhật chuẩn hiện hành thành 80% ngày 2026-07-31; zero-tolerance giữ nguyên. |
| Kế hoạch validation CP5 | Đạt một phần | Đã có script và log rỗng; cần điền ≥5 người thật, trong đó ≥2 willing users CP1. |
| Kế hoạch dry run/demo | Chưa đạt | Cần tên người trình bày, slide 6 trang và lịch bấm giờ. |

## Kết luận

Artifact kỹ thuật và kiểm thử đã đủ để show CP4. Repo **chưa thể coi là hoàn tất CP4** cho đến khi nhóm tự điền thông tin người thật, duyệt evidence và xác nhận phân công. Không được tạo dữ liệu giả cho các mục này.

## Việc nhóm phải làm trực tiếp

1. Điền nhóm, zone và tên thành viên trong `spec.md`/`README.md`.
2. Hai thành viên duyệt độc lập ít nhất 20 turn; sau đó duyệt mẫu evidence và cập nhật §1–§2.
3. Ghi tên ít nhất 3 willing users và lịch validation.
4. Phân công người làm validation, slide và dry run.
