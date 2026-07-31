# VLearn Tutor Frontend

Frontend React/Vite hiển thị trình đọc PDF và chatbot trong cùng màn hình.

## Luồng chính

- Khi đang mở tài liệu, frontend gửi `document_id` và `active_page`.
- Page attachment gửi một phần tử trong `attached_pages`.
- Bôi đen văn bản tạo `text_selection`; tool `Khoanh vùng hỏi AI` tạo `visual_region`.
- Một lần chỉ có một context attachment; context mới thay context cũ.
- Chat dùng `POST /api/v1/tutor/query`; mỗi cuộc trò chuyện có `session_id` riêng để backend lấy ngữ cảnh các lượt gần nhất.
- Khi local PDF và kho nội dung đã crawl chưa đủ, UI hiển thị bước consent rồi mới gọi `POST /api/v1/tutor/web-consent`.
- Nút `Cuộc trò chuyện mới` hủy request đang chạy, tạo `session_id` mới và reset chat/context; PDF và annotation không bị xóa.
- Đổi tài liệu hủy request cũ, clear attachment/history và mở session mới; annotation trong `localStorage` vẫn còn.
- Pen, highlighter và eraser chỉ lưu annotation trong `localStorage`; không tạo AI attachment.
- Bấm citation cuộn đến trang tương ứng và nháy sáng page card trong 1,5 giây.
- Divider desktop lưu độ rộng bằng key `vlearn-chat-panel-width`; dưới 980px giao diện chuyển sang bố cục dọc.

## Chạy và kiểm tra

```powershell
npm install
Copy-Item .env.example .env
npm run dev
```

Production build check: `npm run build`.

Ở chế độ dev, Vite proxy `/api` sang `http://localhost:8000`. Production build được
FastAPI phục vụ từ `frontend/dist`; Docker tự build bundle này. Có thể đặt API khác
bằng `VITE_API_BASE_URL`, khóa học bằng `VITE_COURSE_ID`, và người dùng demo bằng
`VITE_USER_ID`. `VITE_ENABLE_DEBUG_PANEL` mặc định là `false`.
