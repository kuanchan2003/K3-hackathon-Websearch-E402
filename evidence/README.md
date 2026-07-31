# Evidence

Thư mục này chứa artifact phục vụ `spec.md` §1–§2.

## File

- `mining-method.md`: phương pháp và taxonomy có thể kiểm tra lại.
- `chatlog-labels.csv`: mẫu 200 turn, được sinh tự động và bắt buộc duyệt thủ công.
- `evidence-summary.md`: số liệu sơ bộ và hạn chế.
- `quotes.md`: trích dẫn ngắn theo mã turn.
- `survey-questionnaire.md`: kịch bản khảo sát không dẫn dắt.
- `survey-responses.csv`: bảng nhập phản hồi của ít nhất 20 người ngoài nhóm.
- `survey-summary.md`: khung tổng hợp kết quả khảo sát sau khi thu đủ phản hồi.
- `chatlog-labels-ai-review-final.csv`: bản nhãn do AI reviewer đề xuất; không thay thế human review.
- `chatlog-labels-ai-review-report.md`: phương pháp, phân bố, hạn chế và các bước cần người xác nhận.

## Chạy lại mining

```powershell
python scripts/mine_chatlog.py
```

Không chạy lại sau khi đã sửa nhãn thủ công nếu chưa sao lưu, vì công cụ sẽ tạo lại `chatlog-labels.csv`.

## Trước khi đưa vào spec

- Duyệt thủ công đủ 200 dòng.
- Đối chiếu lại mọi quote với CSV nguồn.
- Chỉ báo cáo số đã duyệt.
- Luôn ghi mẫu số khi dùng rating.
- Không commit nguyên data pack vào repo nộp bài.
