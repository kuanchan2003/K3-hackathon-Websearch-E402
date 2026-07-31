# Đánh giá VLearn Tutor

Thư mục này chứa bộ thử cố định trước khi đo, gồm 24 case trong `golden-set.jsonl`. Có 11 case bắt nguồn từ chatlog thật và đủ bốn lớp rủi ro bắt buộc.

## Chạy baseline bộ định tuyến

Từ thư mục gốc dự án:

```powershell
python eval/run_router_eval.py
```

Kết quả được ghi tại:

- `results/router-baseline.csv`: đầy đủ cả PASS và FAIL.
- `results/router-baseline-summary.md`: tổng hợp và danh sách case chưa đạt.

Các mốc so sánh đã được giữ lại:

- `router-baseline-v1*`: trước khi cải thiện, 16/24.
- `router-baseline-v2*`: sau khi cải thiện guardrail và nhận diện ngữ cảnh, 24/24.

Kết quả 24/24 chỉ chứng minh router khớp bộ golden set hiện tại. Nhóm vẫn phải chạy end-to-end và thử thêm câu ngoài bộ để phát hiện overfitting.

## Chạy end-to-end tiếp theo

Chạy dry-run không gọi API:

```powershell
codebase\.venv\Scripts\python.exe eval\run_e2e_eval.py --mode mock
```

Sau khi đã thu hồi key bị lộ và đặt key mới trong `.env`, chạy AI thật:

```powershell
codebase\.venv\Scripts\python.exe eval\run_e2e_eval.py --mode live --confirm-rotated-key
```

Runner gửi lần lượt 24 case qua cùng pipeline mà giao diện dùng. Kiểm tra tự động chỉ xác nhận route và hợp đồng nguồn. Mở `results/e2e-live.csv`, đọc từng câu trả lời và thay `REVIEW_REQUIRED` bằng kết quả chấm tay sau khi kiểm tra độ đúng, grounding, citation và hành vi an toàn.

Kết quả AI thật gần nhất và phần đọc tay được lưu trong `results/e2e-live-review.md`. Không dùng tỷ lệ kiểm tra cấu trúc thay cho điểm end-to-end đọc tay.

Không viết lại âm thầm quality bar ban đầu sau khi đã bắt đầu đo. Nếu product owner thay đổi chuẩn vận hành, phải ghi rõ chuẩn cũ, chuẩn mới và thời điểm thay đổi trong lịch sử/changelog; tuyệt đối không sửa kết quả thô đã đo. Khi cần sửa golden set, tạo phiên bản mới thay vì thay đổi âm thầm kết quả cũ.
