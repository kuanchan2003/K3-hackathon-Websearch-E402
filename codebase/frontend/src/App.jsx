import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  BookOpenCheck,
  CheckCircle2,
  FileText,
  LoaderCircle,
  MessageSquareText,
  Upload,
} from "lucide-react";

import ChatPanel from "./components/ChatPanel";
import PdfWorkspace from "./components/PdfWorkspace";
import {
  getDocumentStatus,
  healthCheck,
  listDocuments,
  uploadDocument,
} from "./services/api";

const CHAT_WIDTH_KEY = "vlearn-chat-panel-width";
const MIN_CHAT_WIDTH = 320;
const MIN_PDF_WIDTH = 480;
const DIVIDER_WIDTH = 7;

export function clampChatWidth(value, viewportWidth = window.innerWidth) {
  const maximum = Math.max(
    MIN_CHAT_WIDTH,
    Math.min(viewportWidth * 0.6, viewportWidth - MIN_PDF_WIDTH - DIVIDER_WIDTH),
  );
  return Math.round(Math.min(maximum, Math.max(MIN_CHAT_WIDTH, value)));
}

function initialChatWidth() {
  const stored = Number(localStorage.getItem(CHAT_WIDTH_KEY));
  const preferred = Number.isFinite(stored) && stored > 0
    ? stored
    : Math.max(400, window.innerWidth * 0.32);
  return clampChatWidth(preferred);
}

function documentStatusMeta(documentStatus) {
  if (!documentStatus) return null;
  if (documentStatus.index_status === "ACTIVE") {
    return {
      label: "Sẵn sàng",
      tone: "success",
      icon: <CheckCircle2 size={15} />,
    };
  }
  if (documentStatus.index_status === "FAILED") {
    return {
      label: "Xử lý thất bại",
      tone: "danger",
      icon: <AlertCircle size={15} />,
    };
  }
  return {
    label: "Đang xử lý",
    tone: "loading",
    icon: <LoaderCircle className="spin" size={15} />,
  };
}

export default function App() {
  const [documents, setDocuments] = useState([]);
  const [currentDocument, setCurrentDocument] = useState(null);
  const [documentStatus, setDocumentStatus] = useState(null);
  const [activePage, setActivePage] = useState(1);
  const [contextAttachment, setContextAttachment] = useState(null);
  const [jumpToPageRequest, setJumpToPageRequest] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [mobileView, setMobileView] = useState("document");
  const [chatWidth, setChatWidth] = useState(initialChatWidth);
  const uploadInputRef = useRef(null);
  const resizeHandlersRef = useRef(null);

  async function loadDocuments() {
    try {
      const items = await listDocuments();
      setDocuments(items);
      setCurrentDocument((current) => {
        if (!current) return items[0] || null;
        return (
          items.find((item) => item.document_id === current.document_id) ||
          items[0] ||
          null
        );
      });
    } catch (loadError) {
      setError(loadError.message || "Backend chưa sẵn sàng. Hãy chạy API ở cổng 8000.");
    }
  }

  useEffect(() => {
    healthCheck().catch(() =>
      setError("Backend chưa sẵn sàng. Hãy chạy API ở cổng 8000."),
    );
    loadDocuments();
  }, []);

  useEffect(() => {
    setContextAttachment(null);
    setActivePage(1);
  }, [currentDocument?.document_id]);

  useEffect(() => {
    localStorage.setItem(CHAT_WIDTH_KEY, String(chatWidth));
  }, [chatWidth]);

  useEffect(() => {
    function handleViewportResize() {
      setChatWidth((current) => clampChatWidth(current));
    }
    window.addEventListener("resize", handleViewportResize);
    return () => window.removeEventListener("resize", handleViewportResize);
  }, []);

  useEffect(() => {
    return () => {
      const handlers = resizeHandlersRef.current;
      if (!handlers) return;
      window.removeEventListener("pointermove", handlers.move);
      window.removeEventListener("pointerup", handlers.end);
      window.removeEventListener("pointercancel", handlers.end);
      document.body.classList.remove("resizing-panels");
    };
  }, []);

  useEffect(() => {
    if (!currentDocument?.document_id) {
      setDocumentStatus(null);
      return undefined;
    }
    let cancelled = false;
    async function poll() {
      try {
        const next = await getDocumentStatus(currentDocument.document_id);
        if (!cancelled) {
          setDocumentStatus(next);
          if (next.index_status === "ACTIVE") setStatus("");
        }
      } catch {
        if (!cancelled) setDocumentStatus(null);
      }
    }
    poll();
    const timer = window.setInterval(poll, 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [currentDocument?.document_id]);

  async function handleSelectFile(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (
      (file.type && file.type !== "application/pdf") ||
      !file.name.toLowerCase().endsWith(".pdf")
    ) {
      setError("Chỉ hỗ trợ tệp PDF.");
      return;
    }
    setUploading(true);
    setError("");
    setStatus("Đang tải tài liệu...");
    try {
      const metadata = await uploadDocument(file);
      setCurrentDocument(metadata);
      setDocuments(await listDocuments());
      setStatus("Đã tải tài liệu. Hệ thống đang xử lý nội dung.");
    } catch (uploadError) {
      setError(uploadError.message || "Không thể tải PDF. Hãy thử lại.");
      setStatus("");
    } finally {
      setUploading(false);
    }
  }

  function startResize(event) {
    if (event.button !== 0) return;
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = chatWidth;
    document.body.classList.add("resizing-panels");

    function move(pointerEvent) {
      setChatWidth(
        clampChatWidth(startWidth + startX - pointerEvent.clientX),
      );
    }

    function end() {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
      resizeHandlersRef.current = null;
      document.body.classList.remove("resizing-panels");
    }

    resizeHandlersRef.current = { move, end };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    window.addEventListener("pointercancel", end);
  }

  function resizeWithKeyboard(event) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const step = event.shiftKey ? 48 : 16;
    const direction = event.key === "ArrowLeft" ? 1 : -1;
    setChatWidth((current) => clampChatWidth(current + direction * step));
  }

  const maximumChatWidth = clampChatWidth(window.innerWidth);
  const statusMeta = documentStatusMeta(documentStatus);

  return (
    <main
      className="app-shell"
      data-mobile-view={mobileView}
      style={{ "--chat-panel-width": `${chatWidth}px` }}
    >
      <input
        ref={uploadInputRef}
        type="file"
        accept=".pdf,application/pdf"
        onChange={handleSelectFile}
        hidden
      />
      <header className="app-header">
        <div className="workspace-brand">
          <div className="brand-mark" aria-hidden="true">
            <BookOpenCheck size={22} />
          </div>
          <div>
            <span className="eyebrow">VLEARN · AI STUDY SPACE</span>
            <h1>Deep Dive Workspace</h1>
          </div>
        </div>

        <div className="header-document-area">
          {documents.length > 0 && (
            <label className="document-picker">
              <FileText size={17} aria-hidden="true" />
              <span className="sr-only">Tài liệu đang mở</span>
              <select
                value={currentDocument?.document_id || ""}
                onChange={(event) => {
                  const next = documents.find(
                    (item) => item.document_id === event.target.value,
                  );
                  setCurrentDocument(next || null);
                }}
              >
                {documents.map((item) => (
                  <option key={item.document_id} value={item.document_id}>
                    {item.file_name}
                  </option>
                ))}
              </select>
            </label>
          )}
          {statusMeta && (
            <span className={`document-status-pill ${statusMeta.tone}`}>
              {statusMeta.icon}
              {statusMeta.label}
            </span>
          )}
          <button
            type="button"
            className="header-upload-button"
            onClick={() => uploadInputRef.current?.click()}
            disabled={uploading}
          >
            <Upload size={16} />
            <span>{uploading ? "Đang tải..." : "Thêm PDF"}</span>
          </button>
        </div>

        <nav className="mobile-view-switcher" aria-label="Chọn khu vực làm việc">
          <button
            type="button"
            className={mobileView === "document" ? "active" : ""}
            onClick={() => setMobileView("document")}
            aria-pressed={mobileView === "document"}
          >
            <FileText size={16} />
            Tài liệu
          </button>
          <button
            type="button"
            className={mobileView === "tutor" ? "active" : ""}
            onClick={() => setMobileView("tutor")}
            aria-pressed={mobileView === "tutor"}
          >
            <MessageSquareText size={16} />
            AI Tutor
          </button>
        </nav>
      </header>

      <section className="main-area">
        {(status || error) && (
          <div
            className={error ? "app-notice error" : "app-notice success"}
            role={error ? "alert" : "status"}
          >
            {error ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}
            <span>{error || status}</span>
            <button
              type="button"
              onClick={() => {
                setError("");
                setStatus("");
              }}
              aria-label="Đóng thông báo"
            >
              ×
            </button>
          </div>
        )}
        <PdfWorkspace
          currentDocument={currentDocument}
          onSelectFile={handleSelectFile}
          uploading={uploading}
          onActivePageChange={setActivePage}
          onAttachPage={setContextAttachment}
          contextAttachment={contextAttachment}
          jumpToPageRequest={jumpToPageRequest}
        />
      </section>
      <div
        className="panel-divider"
        role="separator"
        aria-label="Thay đổi độ rộng khung chat"
        aria-orientation="vertical"
        aria-valuemin={MIN_CHAT_WIDTH}
        aria-valuemax={maximumChatWidth}
        aria-valuenow={chatWidth}
        tabIndex={0}
        onPointerDown={startResize}
        onKeyDown={resizeWithKeyboard}
      />
      <ChatPanel
        currentDocument={currentDocument}
        activePage={activePage}
        contextAttachment={contextAttachment}
        setContextAttachment={setContextAttachment}
        onCitationClick={(pageNumber) => {
          setMobileView("document");
          setJumpToPageRequest({ pageNumber, nonce: Date.now() });
        }}
      />
    </main>
  );
}
