import { useCallback, useEffect, useRef, useState } from "react";
import {
  Bot,
  FileQuestion,
  ListChecks,
  RotateCcw,
  Send,
  Sparkles,
} from "lucide-react";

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
    "**Xin chào, mình là VLearn Tutor.**\n\nMình sẽ giúp bạn hiểu sâu tài liệu, luôn kèm nguồn và đúng ngữ cảnh trang đang học.",
  localOnly: true,
};
const STARTER_PROMPTS = [
  {
    icon: Sparkles,
    label: "Tóm tắt nội dung chính",
    prompt: "Hãy tóm tắt những ý chính trong tài liệu này.",
  },
  {
    icon: FileQuestion,
    label: "Giải thích trang hiện tại",
    prompt: "Hãy giải thích nội dung quan trọng ở trang hiện tại.",
  },
  {
    icon: ListChecks,
    label: "Tạo câu hỏi ôn tập",
    prompt: "Hãy tạo 5 câu hỏi giúp tôi ôn tập nội dung tài liệu.",
  },
];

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
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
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
            <div className="chat-title">
              <h2>AI Tutor</h2>
              <span className="online-dot" aria-hidden="true" />
            </div>
            <p>Dựa trên tài liệu khóa học</p>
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

      <div
        className="messages"
        ref={listRef}
        role="log"
        aria-live="polite"
        aria-busy={loading}
      >
        {messages.map((message, index) => (
          <ChatMessage
            key={`${message.role}-${message.requestId || index}`}
            message={message}
            onCitationClick={onCitationClick}
            onConsent={(decision) => handleConsent(index, decision)}
            showDebug={enableDebugPanel}
          />
        ))}
        {messages.length === 1 && !loading && (
          <div className="prompt-starters">
            <span>Gợi ý bắt đầu</span>
            <div>
              {STARTER_PROMPTS.map(({ icon: Icon, label, prompt }) => (
                <button
                  type="button"
                  key={label}
                  onClick={() => {
                    setInput(prompt);
                    inputRef.current?.focus();
                  }}
                >
                  <Icon size={16} />
                  {label}
                </button>
              ))}
            </div>
          </div>
        )}
        {loading && !messages.some((message) => message.consentLoading) && (
          <article className="chat-message assistant">
            <div className="message-avatar" aria-hidden="true">
              <Bot size={15} />
            </div>
            <div className="message-bubble loading-bubble">
              <div className="typing-dots" aria-hidden="true">
                <span />
                <span />
                <span />
              </div>
              <p className="message-status">Đang tìm trong tài liệu...</p>
            </div>
          </article>
        )}
      </div>

      {isOver && (
        <div className="drop-hint">
          <FileQuestion size={26} />
          <strong>Thả trang vào Tutor</strong>
          <span>Mình sẽ dùng trang này làm ngữ cảnh trả lời.</span>
        </div>
      )}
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
        <div className="composer-box">
          <textarea
            ref={inputRef}
            id="chat-input"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              attachment
                ? "Hỏi về nội dung đã gắn..."
                : "Hỏi bất cứ điều gì về tài liệu..."
            }
            rows={2}
          />
          <div className="composer-footer">
            <span>Enter để gửi · Shift + Enter để xuống dòng</span>
            <button
              className="send-button"
              onClick={handleSend}
              disabled={!input.trim() || loading}
              aria-label="Gửi câu hỏi"
              title="Gửi câu hỏi"
            >
              <Send size={17} />
              <span>Gửi</span>
            </button>
          </div>
        </div>
        <p className="composer-disclaimer">
          Câu trả lời có thể chưa hoàn hảo — hãy kiểm tra lại nguồn trích dẫn.
        </p>
      </div>
    </aside>
  );
}
