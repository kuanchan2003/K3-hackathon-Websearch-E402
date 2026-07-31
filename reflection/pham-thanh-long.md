# Reflection cá nhân — Phạm Thành Long

- **Mã học viên:** 2A202601259
- **Vai trò:** Giao diện và luồng tương tác slide–chat

## Phần tôi phụ trách

Tôi phụ trách giao diện Streamlit gồm vùng hiển thị slide và vùng chat với AI tutor. Luồng chính cho phép học viên nhập câu hỏi trực tiếp hoặc bôi đen nội dung trên slide để gửi kèm ngữ cảnh. Tôi cũng phụ trách cách hiển thị badge nguồn, citation, lý do chọn route và hành động “Chỉ dùng bài giảng”, giúp người học phân biệt nội dung trong khóa với kiến thức mở rộng.

## AI đã hỗ trợ tôi như thế nào

AI hỗ trợ tạo cấu trúc giao diện ban đầu, đề xuất CSS, phân tích lỗi Streamlit và gợi ý cách quản lý trạng thái lựa chọn văn bản qua các lần rerun. Tôi dùng các gợi ý đó như bản nháp kỹ thuật, sau đó kiểm tra lại trên flow thật vì lỗi trạng thái giao diện thường không thể phát hiện chỉ bằng việc đọc code.

## Failure tôi học được

Một lỗi thực tế là sau khi người dùng bỏ chọn phần văn bản trên slide, khung “Đoạn bôi đen” vẫn còn trong khu vực chat. Điều này làm người dùng tưởng AI vẫn đang dùng ngữ cảnh cũ. Ngoài ra, avatar ký tự tùy chỉnh từng gây `StreamlitAPIException`, khiến toàn bộ vùng chat không hoạt động. Hai lỗi này cho thấy một chi tiết UI nhỏ có thể làm sai mental model về nguồn hoặc chặn toàn bộ demo.

## Bài học

Tôi học được rằng giao diện AI không chỉ cần đẹp mà phải thể hiện đúng trạng thái và phạm vi dữ liệu đang được dùng. Với sản phẩm có nhiều nguồn, badge, citation và trạng thái đoạn chọn là một phần của tính đúng đắn chứ không chỉ là trang trí. Khi kiểm thử, tôi cần chạy cả thao tác chọn, bỏ chọn, hỏi tiếp và sinh lại câu trả lời thay vì chỉ kiểm happy path.


