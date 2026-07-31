import { FileText, MessageSquareText, SearchCheck, Upload } from "lucide-react";

export default function PdfUploadEmptyState({ onSelectFile, uploading }) {
  return (
    <div className="empty-state">
      <div className="upload-dropzone">
        <div className="empty-icon" aria-hidden="true">
          <FileText size={30} />
          <span><Upload size={13} /></span>
        </div>
        <span className="empty-eyebrow">BẮT ĐẦU KHÔNG GIAN HỌC</span>
        <h2>Đưa tài liệu vào, cùng học sâu hơn</h2>
        <p>
          Tải lên slide hoặc giáo trình PDF. Tutor sẽ đọc, truy xuất đúng trang
          và trả lời kèm nguồn.
        </p>
        <label
          className="primary-button"
          tabIndex={uploading ? -1 : 0}
          onKeyDown={(event) => {
            if ((event.key === "Enter" || event.key === " ") && !uploading) {
              event.preventDefault();
              event.currentTarget.querySelector("input")?.click();
            }
          }}
        >
          <Upload size={18} />
          {uploading ? "Đang tải tài liệu..." : "Chọn tài liệu PDF"}
          <input
            type="file"
            accept=".pdf,application/pdf"
            onChange={onSelectFile}
            disabled={uploading}
            hidden
          />
        </label>
        <span className="upload-hint">Định dạng PDF · Tối đa 50 MB</span>
      </div>
      <div className="empty-features">
        <span><SearchCheck size={15} /> Trích dẫn đúng trang</span>
        <span><MessageSquareText size={15} /> Hỏi đáp theo ngữ cảnh</span>
      </div>
    </div>
  );
}
