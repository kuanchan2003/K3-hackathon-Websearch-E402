# Báo cáo AI review `chatlog-labels`

Ngày review: 2026-07-31.

## Phạm vi và trạng thái

- Đã nối đủ 200 `turn_id` với message student/tutor gốc.
- Reviewer cuối: `gpt-4.1-mini`, sau hai vòng hiệu chỉnh rubric.
- Kiểm tra calibration 20 dòng đầu: 19/20 phù hợp; case còn lại (`T0025`) được override có truy vết.
- Đã audit riêng các nhóm dễ nhầm `AMBIGUOUS`, `OTHER`, `EXTERNAL_KNOWLEDGE_NEEDED` và ghi 11 override tại `chatlog-labels-ai-review-overrides.csv`.
- File gốc `chatlog-labels.csv` không bị sửa.
- Cả 200 dòng giữ trạng thái `ai_reviewed_needs_human_confirmation`; không dòng nào được khai là `human_reviewed`.

## Phân bố nhãn đề xuất

| Nhãn | Số turn | Tỷ lệ |
|---|---:|---:|
| `SLIDE_SUFFICIENT` | 104 | 52,0% |
| `RETRIEVAL_FAILURE` | 39 | 19,5% |
| `OUT_OF_SCOPE` | 31 | 15,5% |
| `AMBIGUOUS` | 13 | 6,5% |
| `DEEPER_EXPLANATION` | 10 | 5,0% |
| `EXTERNAL_KNOWLEDGE_NEEDED` | 2 | 1,0% |
| `OTHER` | 1 | 0,5% |

78/200 nhãn khác với auto seed ban đầu. Đây là lý do không được dùng số tự động cũ làm evidence chính thức.

## Citation

- `not_applicable`: 159 turn.
- `needs_human_source_check`: 41 turn.
- `supported`: 0 turn được AI tự xác nhận.

AI reviewer không có bản slide đầy đủ tương ứng cho mọi `day_code`, nên không thể chứng minh citation thực sự hỗ trợ claim. Hai thành viên phải mở slide/transcript và xác nhận 41 turn này.

## Tín hiệu đối với quyết định sản phẩm

Trong bản đề xuất, `RETRIEVAL_FAILURE` chiếm 39/200 (19,5%), trong khi `DEEPER_EXPLANATION` + `EXTERNAL_KNOWLEDGE_NEEDED` chỉ chiếm 12/200 (6,0%). Nếu duyệt người thật vẫn giữ tương quan này, evidence đang ủng hộ **Retrieval Repair** mạnh hơn Smart Source Router. Nhóm phải giải thích rõ vì sao vẫn giữ lát cắt hiện tại, kết hợp retrieval repair vào lát cắt, hoặc đổi quyết định; không nên bỏ qua tín hiệu bất lợi.

## Việc con người còn phải làm

1. Hai thành viên chấm độc lập 20 turn đầu và ghi hai file riêng.
2. So với đề xuất AI; thống nhất mọi bất đồng bằng taxonomy, không theo đa số máy móc.
3. Duyệt 180 turn còn lại, ưu tiên 78 turn AI đổi nhãn và 41 turn cần kiểm tra citation.
4. Chỉ sau khi mở đúng slide/transcript mới điền `citation_supports_answer`.
5. Khi đã xác nhận, cập nhật file chính và đổi trạng thái từng dòng thành `human_reviewed`.

## Artifact

- `chatlog-labels-ai-review-v3.csv`: output reviewer trước audit nội dung.
- `chatlog-labels-ai-review-overrides.csv`: 11 sửa đổi có lý do.
- `chatlog-labels-ai-review-final.csv`: bản đề xuất cuối đã hợp nhất.
- `scripts/ai_review_chatlog_labels.py`: pipeline review tái lập được.
- `scripts/apply_ai_review_overrides.py`: pipeline merge override.
