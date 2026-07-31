import { useCallback, useEffect, useRef, useState } from "react";
import { Bot, RotateCcw, Send } from "lucide-react";

import { PDF_PAGE_MIME } from "../constants/dragTypes";
import {
  askTutor,
  COURSE_ID,
  submitWebConsent,
} from "../services/api";
import ChatMessage from "./ChatMessage";
import PageAttachment from "./PageAttachment";

const enableDebugPanel = import.meta.env.VITE_ENABLE_DEBUG_PANEL === "true";
const WELCOME_MESSAGE = {
  role: "assistant",
  content:
    "Xin chào! Bạn có thể nhập câu hỏi, kéo một trang PDF hoặc bôi đen văn bản để hỏi Tutor.",
  localOnly: true,
};

function createSessionId() {
  if (globalThis.crypto?.randomUUID) return `web_${crypto.randomUUID()}`;
  return `web_${Date.now()}_${Math.random().toString(36).slice(2)}`;
}

function readPagePayload(dataTransfer) {
  const raw =
    dataTransfer.getData(PDF_PAGE_MIME) ||
    dataTransfer.getData("text/plain");
  if (!raw) return null;
  try {
    const payload = JSON.parse(raw);
    if (
      !["page", "text_selection", "visual_region"].includes(payload.type) ||
      typeof payload.documentId !== "string" ||
      !Number.isInteger(payload.pageNumber) ||
      payload.pageNumber < 1
    ) {
      return null;
    }
    return payload;
  } catch {
    return null;
  }
}

function responseContent(response) {
  if (response.status === "consent_required") {
    return response.local_answer || response.message || "";
  }
  return response.answer || response.message || "Không có nội dung trả lời.";
}

function responseMessage(response) {
  return {
    role: "assistant",
    content: responseContent(response),
    requestId: response.request_id,
    responseStatus: response.status,
    consentMessage: response.consent_message,
    consentPending: response.status === "consent_required",
    citations: response.citations || [],
    trace: response.trace,
    answerMode: response.answer_mode,
    aiMode: response.ai_mode,
    scopeStatus: response.scope_status,
  };
}

export default function ChatPanel({
  currentDocument,
  activePage,
  contextAttachment,
  setContextAttachment,
  onCitationClick,
}) {
  const [messages, setMessages] = useState([WELCOME_MESSAGE]);
  const [input, setInput] = useState("");
  const [attachment, setAttachment] = useState(null);
  const [sessionId, setSessionId] = useState(createSessionId);
  const [isOver, setIsOver] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const listRef = useRef(null);
  const inputRef = useRef(null);
  const dragEnterCount = useRef(0);
  const abortControllerRef = useRef(null);
  const previousDocumentIdRef = useRef(
    currentDocument?.document_id || null,
  );

  const resetConversation = useCallback(
    ({ preserveInput = false } = {}) => {
      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
      setSessionId(createSessionId());
      setMessages([WELCOME_MESSAGE]);
      setAttachment(null);
      setContextAttachment?.(null);
      setLoading(false);
      setError("");
      if (!preserveInput) setInput("");
      window.requestAnimationFrame(() => inputRef.current?.focus());
    },
    [setContextAttachment],
  );

  useEffect(() => {
    if (typeof listRef.current?.scrollTo !== "function") return;
    listRef.current.scrollTo({
      top: listRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, loading]);

  useEffect(() => {
    const previous = previousDocumentIdRef.current;
    const next = currentDocument?.document_id || null;
    if (previous !== next) {
      previousDocumentIdRef.current = next;
      resetConversation();
    }
  }, [currentDocument?.document_id, resetConversation]);

  useEffect(
    () => () => abortControllerRef.current?.abort(),
    [],
  );

  useEffect(() => {
    setAttachment(contextAttachment || null);
    if (contextAttachment?.type === "text_selection") {
      setInput((current) => current || "Giải thích đoạn được chọn này.");
    } else if (contextAttachment?.type === "visual_region") {
      setInput(
        (current) =>
          current ||
          "Giải thích nội dung ở trang được chọn dựa trên tài liệu.",
      );
    }
    if (contextAttachment) inputRef.current?.focus();
  }, [contextAttachment]);

  function attachPage(payload) {
    setAttachment(payload);
    setContextAttachment?.(payload);
    setError("");
  }

  function handleDragEnter(event) {
    event.preventDefault();
    dragEnterCount.current += 1;
    setIsOver(true);
  }

  function handleDragOver(event) {
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
  }

  function handleDragLeave() {
    dragEnterCount.current = Math.max(0, dragEnterCount.current - 1);
    if (dragEnterCount.current === 0) setIsOver(false);
  }

  function handleDrop(event) {
    event.preventDefault();
    dragEnterCount.current = 0;
    setIsOver(false);
    const payload = readPagePayload(event.dataTransfer);
    if (!payload) {
      setError("Dữ liệu trang PDF không hợp lệ.");
      return;
    }
    if (
      !currentDocument ||
      payload.documentId !== currentDocument.document_id
    ) {
      setError("Trang này không thuộc tài liệu đang mở.");
      return;
    }
    attachPage(payload);
  }

  async function handleSend() {
    const text = input.trim();
    if (!text || loading) return;

    const controller = new AbortController();
    abortControllerRef.current?.abort();
    abortControllerRef.current = controller;
    const selectedAttachment = attachment;
    setMessages((current) => [
      ...current,
      { role: "user", content: text, attachment: selectedAttachment },
    ]);
    setInput("");
    setLoading(true);
    setError("");

    try {
      const contextualPage = selectedAttachment?.pageNumber || activePage || null;
      const response = await askTutor(
        {
          session_id: sessionId,
          course_id: COURSE_ID,
          document_id: currentDocument?.document_id || null,
          page_number: currentDocument ? contextualPage : null,
          selected_text:
            selectedAttachment?.type === "text_selection"
              ? selectedAttachment.selectedText?.slice(0, 5000) || null
              : null,
          message: text,
          web_search: false,
          use_crawled_content: true,
        },
        controller.signal,
      );
      setMessages((current) => [...current, responseMessage(response)]);
      setAttachment(null);
      setContextAttachment?.(null);
    } catch (requestError) {
      if (requestError.name !== "AbortError") {
        setError(
          requestError.message ||
            "Không thể gửi câu hỏi. Hãy thử lại.",
        );
      }
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
        setLoading(false);
      }
    }
  }

  async function handleConsent(messageIndex, decision) {
    const message = messages[messageIndex];
    if (!message?.requestId || loading) return;
    const controller = new AbortController();
    abortControllerRef.current = controller;
    setLoading(true);
    setError("");
    setMessages((current) =>
      current.map((item, index) =>
        index === messageIndex
          ? { ...item, consentPending: false, consentLoading: true }
          : item,
      ),
    );
    try {
      const response = await submitWebConsent(
        message.requestId,
        decision,
        controller.signal,
      );
      setMessages((current) =>
        current.map((item, index) =>
          index === messageIndex
            ? {
                ...responseMessage(response),
                consentDecision: decision,
              }
            : item,
        ),
      );
    } catch (consentError) {
      if (consentError.name !== "AbortError") {
        setError(consentError.message || "Không thể ghi nhận lựa chọn tìm web.");
        setMessages((current) =>
          current.map((item, index) =>
            index === messageIndex
              ? { ...item, consentPending: true, consentLoading: false }
              : item,
          ),
        );
      }
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
        setLoading(false);
      }
    }
  }

  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      handleSend();
    }
  }

  return (
    <aside
      className={isOver ? "chat-panel drag-over" : "chat-panel"}
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <header className="chat-header">
        <div className="chat-title-row">
          <div className="bot-icon" aria-hidden="true">
            <Bot size={20} />
          </div>
          <div>
            <h2>VLearn Tutor</h2>
            <p>Trợ lý học tập theo ngữ cảnh</p>
          </div>
        </div>
        <button
          type="button"
          className="reset-chat-button"
          onClick={() => resetConversation()}
          aria-label="Tạo cuộc trò chuyện mới"
          title="Tạo cuộc trò chuyện mới"
        >
          <RotateCcw size={16} />
          <span>Cuộc trò chuyện mới</span>
        </button>
      </header>

      <div className="messages" ref={listRef}>
        {messages.map((message, index) => (
          <ChatMessage
            key={`${message.role}-${message.requestId || index}`}
            message={message}
            onCitationClick={onCitationClick}
            onConsent={(decision) => handleConsent(index, decision)}
            showDebug={enableDebugPanel}
          />
        ))}
        {loading && (
          <article className="chat-message assistant">
            <div className="message-bubble">
              <p className="message-status">Đang xử lý yêu cầu...</p>
            </div>
          </article>
        )}
      </div>

      {isOver && <div className="drop-hint">Thả trang PDF vào đây</div>}
      {error && <div className="inline-error">{error}</div>}

      <div className="composer">
        <PageAttachment
          attachment={attachment}
          onRemove={() => {
            setAttachment(null);
            setContextAttachment?.(null);
          }}
        />
        <label htmlFor="chat-input" className="sr-only">
          Câu hỏi cho Tutor
        </label>
        <textarea
          ref={inputRef}
          id="chat-input"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={
            attachment
              ? "Hỏi về nội dung đã gắn..."
              : "Nhập câu hỏi cho Tutor..."
          }
          rows={3}
        />
        <button
          className="send-button"
          onClick={handleSend}
          disabled={!input.trim() || loading}
          aria-label="Gửi câu hỏi"
          title="Gửi câu hỏi"
        >
          <Send size={18} />
          Gửi
        </button>
      </div>
    </aside>
  );
}
