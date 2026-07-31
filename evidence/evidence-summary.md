# Tổng hợp evidence từ chatlog

> Trạng thái: **số liệu sơ bộ do quy tắc tự động tạo, chưa phải evidence chính thức**. Nhóm phải duyệt thủ công `chatlog-labels.csv` và đổi `review_status` thành `human_reviewed` trước khi đưa các tỷ lệ mẫu vào `spec.md`.

## Quy mô dữ liệu

- Toàn bộ nguồn: 1261 turn.
- User duy nhất trong toàn bộ nguồn: 369.
- Mẫu gắn nhãn: 200 turn, lấy mỗi turn thứ 6 sau khi sắp xếp theo `turn_id`.

## Kết quả mẫu 200 turn — chưa duyệt thủ công

| Nhãn chính | Số turn | Tỷ lệ | User duy nhất |
|---|---:|---:|---:|
| `AMBIGUOUS` | 1 | 0.5% | 1 |
| `DEEPER_EXPLANATION` | 14 | 7.0% | 11 |
| `OTHER` | 61 | 30.5% | 49 |
| `OUT_OF_SCOPE` | 1 | 0.5% | 1 |
| `RETRIEVAL_FAILURE` | 36 | 18.0% | 31 |
| `SLIDE_SUFFICIENT` | 87 | 43.5% | 68 |

## Tín hiệu toàn bộ dữ liệu — dò bằng cụm từ

- 582/1261 turn không có citation (46.2%).
- 191 turn chứa tín hiệu tutor thừa nhận không tìm thấy/không có nội dung.
- Các turn failure này ảnh hưởng 127 user duy nhất.
- Rating trong nhóm failure: down=12, up=0, không rating=179.

## Cách sử dụng đúng

1. Hai thành viên duyệt độc lập 20 dòng đầu.
2. Thống nhất lại taxonomy nếu bất đồng quá 4/20 dòng.
3. Duyệt toàn bộ 200 dòng, sửa nhãn và điền ghi chú cho case khó.
4. Chạy lại phần tổng hợp hoặc tính pivot từ file đã duyệt.
5. Chỉ đưa số đã duyệt thủ công vào `spec.md`.

## Hạn chế

- Cụm từ “không tìm thấy” chứng minh retrieval/fallback đang thất bại, chưa tự nó chứng minh học viên muốn tìm web.
- `citation_supports_answer` và kiến thức ngoài không thể xác định đáng tin chỉ bằng keyword; bắt buộc duyệt tay.
- Rating rất thưa, vì vậy phải luôn báo cả tử số và mẫu số.
