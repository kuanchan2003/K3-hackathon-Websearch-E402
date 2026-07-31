import {
  ChevronDown,
  ChevronUp,
  Eraser,
  Highlighter,
  MousePointer2,
  PenLine,
  RotateCcw,
  ScanSearch,
  Trash2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

const colors = [
  { label: "Đỏ", value: "#dc2626" },
  { label: "Xanh dương", value: "#4f46e5" },
  { label: "Xanh lá", value: "#16a34a" },
  { label: "Vàng", value: "#eab308" },
  { label: "Cam", value: "#f97316" },
  { label: "Đen", value: "#111827" },
];

const tools = [
  { id: "pointer", label: "Chọn và cuộn", icon: MousePointer2 },
  { id: "pen", label: "Bút vẽ", icon: PenLine },
  { id: "highlighter", label: "Đánh dấu", icon: Highlighter },
  { id: "eraser", label: "Tẩy", icon: Eraser },
  { id: "ask_region", label: "Khoanh vùng hỏi AI", icon: ScanSearch },
];

export default function PdfToolbar({
  tool,
  setTool,
  color,
  setColor,
  width,
  setWidth,
  zoom,
  setZoom,
  currentPage,
  pageCount,
  onUndo,
  onClear,
  onPreviousPage,
  onNextPage,
  onJumpPage,
}) {
  return (
    <div className="pdf-toolbar" role="toolbar" aria-label="Công cụ PDF">
      <div className="toolbar-section annotation-tools">
        <span className="toolbar-label">Chú thích</span>
        <div className="tool-segment" role="group" aria-label="Chọn công cụ">
          {tools.map(({ id, label, icon: Icon }) => (
            <button
              type="button"
              key={id}
              className={tool === id ? "tool-button active" : "tool-button"}
              onClick={() => setTool(id)}
              title={label}
              aria-label={label}
              aria-pressed={tool === id}
            >
              <Icon size={17} />
            </button>
          ))}
        </div>
      </div>

      <div className="toolbar-section drawing-options">
        <span className="toolbar-label">Nét vẽ</span>
        <div className="swatches" role="group" aria-label="Màu nét vẽ">
          {colors.map((item) => (
            <button
              type="button"
              key={item.value}
              className={color === item.value ? "swatch active" : "swatch"}
              style={{ "--swatch-color": item.value }}
              title={item.label}
              aria-label={item.label}
              aria-pressed={color === item.value}
              onClick={() => setColor(item.value)}
            />
          ))}
        </div>
        <label className="width-control">
          <span className="sr-only">Độ dày nét vẽ</span>
          <input
            type="range"
            min="2"
            max="18"
            value={width}
            onChange={(event) => setWidth(Number(event.target.value))}
            aria-label="Độ dày nét vẽ"
          />
          <output>{width}px</output>
        </label>
      </div>

      <div className="toolbar-section history-tools">
        <span className="toolbar-label">Chỉnh sửa</span>
        <div className="tool-segment" role="group" aria-label="Lịch sử chỉnh sửa">
          <button
            type="button"
            className="tool-button"
            onClick={onUndo}
            title="Hoàn tác trên trang hiện tại"
            aria-label="Hoàn tác trên trang hiện tại"
          >
            <RotateCcw size={17} />
          </button>
          <button
            type="button"
            className="tool-button danger-hover"
            onClick={onClear}
            title="Xóa ghi chú trên trang hiện tại"
            aria-label="Xóa ghi chú trên trang hiện tại"
          >
            <Trash2 size={17} />
          </button>
        </div>
      </div>

      <div className="toolbar-spacer" />

      <div className="toolbar-section document-navigation">
        <span className="toolbar-label">Điều hướng</span>
        <div className="tool-segment" role="group" aria-label="Chuyển trang">
          <button
            type="button"
            className="tool-button"
            onClick={onPreviousPage}
            disabled={!pageCount || currentPage <= 1}
            title="Trang trước"
            aria-label="Trang trước"
          >
            <ChevronUp size={17} />
          </button>
          <label className="page-select">
            <span>Trang</span>
            <select
              value={pageCount ? currentPage : ""}
              disabled={!pageCount}
              onChange={(event) => onJumpPage(Number(event.target.value))}
              aria-label="Chọn trang PDF"
            >
              {Array.from({ length: pageCount }, (_, index) => index + 1).map(
                (page) => (
                  <option key={page} value={page}>
                    {page} / {pageCount}
                  </option>
                ),
              )}
            </select>
          </label>
          <button
            type="button"
            className="tool-button"
            onClick={onNextPage}
            disabled={!pageCount || currentPage >= pageCount}
            title="Trang sau"
            aria-label="Trang sau"
          >
            <ChevronDown size={17} />
          </button>
        </div>
        <div className="tool-segment zoom-control" role="group" aria-label="Thu phóng">
          <button
            type="button"
            className="tool-button"
            onClick={() =>
              setZoom((value) => Math.max(0.7, +(value - 0.1).toFixed(1)))
            }
            title="Thu nhỏ"
            aria-label="Thu nhỏ"
          >
            <ZoomOut size={17} />
          </button>
          <span>{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            className="tool-button"
            onClick={() =>
              setZoom((value) => Math.min(1.8, +(value + 0.1).toFixed(1)))
            }
            title="Phóng to"
            aria-label="Phóng to"
          >
            <ZoomIn size={17} />
          </button>
        </div>
      </div>
    </div>
  );
}
