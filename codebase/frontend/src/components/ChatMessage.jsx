import {
  Bot,
  ExternalLink,
  FileText,
  Globe2,
  Paperclip,
  ShieldCheck,
  UserRound,
} from "lucide-react";

import MessageContent from "./MessageContent";

function providerLabel(aiMode) {
  if (aiMode?.startsWith("openrouter")) return "OpenRouter";
  if (aiMode === "deterministic") return "Chế độ local";
  return "";
}

export default function ChatMessage({
  message,
  onCitationClick,
  onConsent,
  showDebug = false,
}) {
  const isAssistant = message.role === "assistant";
  const badge = providerLabel(message.aiMode);

  return (
    <article className={isAssistant ? "chat-message assistant" : "chat-message user"}>
      <div className="message-avatar" aria-hidden="true">
        {isAssistant ? <Bot size={15} /> : <UserRound size={15} />}
      </div>
      <div className="message-bubble">
        <div className="message-meta">
          <strong>{isAssistant ? "VLearn AI" : "Bạn"}</strong>
          {isAssistant && badge && <span>{badge}</span>}
        </div>
        {message.attachment && (
          <div className="message-attachment">
            <Paperclip size={13} />
            <span>
              {message.attachment.filename} · Trang {message.attachment.pageNumber}
              {message.attachment.type === "text_selection" && " · Đoạn văn bản"}
              {message.attachment.type === "visual_region" && " · Vùng hình ảnh"}
            </span>
          </div>
        )}
        <MessageContent content={message.content} streaming={message.streaming} />
        {message.statusText && !message.content && (
          <p className="message-status">{message.statusText}</p>
        )}
        {isAssistant && message.consentPending && (
          <div className="consent-card">
            <div className="consent-title">
              <ShieldCheck size={17} />
              <strong>Mở rộng phạm vi tìm kiếm?</strong>
            </div>
            <p>{message.consentMessage}</p>
            <div>
              <button
                type="button"
                className="consent-primary"
                onClick={() => onConsent?.("granted")}
              >
                Đồng ý tìm web
              </button>
              <button
                type="button"
                className="consent-secondary"
                onClick={() => onConsent?.("denied")}
              >
                Chỉ dùng tài liệu hiện có
              </button>
            </div>
          </div>
        )}
        {message.consentLoading && (
          <p className="message-status">Đang xử lý lựa chọn...</p>
        )}
        {isAssistant && message.citations?.length > 0 && (
          <div className="citations">
            <div className="citations-label">
              <FileText size={14} />
              Nguồn tham khảo
            </div>
            <div className="citation-row">
              {message.citations.map((citation, index) => {
                const page = citation.page_start;
                const label = page
                  ? `Trang ${page}${citation.page_end > page ? `–${citation.page_end}` : ""}`
                  : citation.title || "Nguồn web";
                return citation.url && !page ? (
                  <a
                    key={`${citation.url}-${index}`}
                    href={citation.url}
                    target="_blank"
                    rel="noreferrer"
                    title={citation.url}
                  >
                    <Globe2 size={13} />
                    <span>{label}</span>
                    <ExternalLink size={12} />
                  </a>
                ) : (
                  <button
                    type="button"
                    key={`${citation.evidence_id || page || "nguon"}-${index}`}
                    onClick={() => page && onCitationClick?.(page)}
                    title={page ? `Đi tới trang ${page}` : label}
                  >
                    <FileText size={13} />
                    {label}
                  </button>
                );
              })}
            </div>
          </div>
        )}
        {showDebug && isAssistant && message.trace && (
          <details className="debug-panel">
            <summary>Thông tin kỹ thuật</summary>
            <pre>{JSON.stringify({
              answer_mode: message.answerMode,
              scope_status: message.scopeStatus,
              trace: message.trace,
            }, null, 2)}</pre>
          </details>
        )}
      </div>
    </article>
  );
}
