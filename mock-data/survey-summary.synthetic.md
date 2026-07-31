# Tổng hợp khảo sát giả — chỉ dùng để thử trình bày

> **SYNTHETIC DATA — KHÔNG DÙNG LÀM EVIDENCE, VALIDATION HOẶC TRÌNH BÀY NHƯ NGƯỜI DÙNG THẬT.**

## Quy mô giả lập

- 20/20 nhân vật giả được đánh dấu ngoài nhóm.
- 15/20 nhân vật giả xác nhận pain theo trường `pain_confirmed`, tương đương 75%.
- Trung vị thời gian của toàn bộ 20 tình huống giả lập: 14,5 phút.
- Trung vị trong 15 tình huống xác nhận pain: 17 phút.

## Cách kích hoạt nguồn ngoài trong dữ liệu giả

| Lựa chọn | Số nhân vật giả |
|---|---:|
| Tutor tự quyết định và hiện nhãn nguồn | 7 |
| Tutor hỏi trước khi tìm | 7 |
| Học viên chủ động bấm “Giải thích sâu hơn” | 6 |

## Cách dùng

- Dùng bảng này để thiết kế slide hoặc dashboard mẫu.
- Khi có khảo sát thật, thay toàn bộ số liệu bằng kết quả từ `evidence/survey-responses.csv`.
- Không trộn quote giả với `evidence/quotes.md`.
