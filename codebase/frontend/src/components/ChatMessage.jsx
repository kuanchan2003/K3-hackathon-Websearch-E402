import MessageContent from "./MessageContent";

function providerLabel(aiMode) {
  if (aiMode === "openrouter") return "OpenRouter";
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
      <div className="message-bubble">
        {message.attachment && (
          <div className="message-attachment">
            {message.attachment.filename} - Trang {message.attachment.pageNumber}
            {message.attachment.type === "text_selection" && " - Đoạn văn bản"}
            {message.attachment.type === "visual_region" && " - Vùng hình ảnh"}
          </div>
        )}
        <MessageContent content={message.content} streaming={message.streaming} />
        {message.statusText && !message.content && (
          <p className="message-status">{message.statusText}</p>
        )}
        {isAssistant && message.consentPending && (
          <div className="consent-card">
            <p>{message.consentMessage}</p>
            <div>
              <button type="button" onClick={() => onConsent?.("granted")}>
                Đồng ý tìm web
              </button>
              <button type="button" onClick={() => onConsent?.("denied")}>
                Chỉ dùng tài liệu hiện có
              </button>
            </div>
          </div>
        )}
        {message.consentLoading && (
          <p className="message-status">Đang xử lý lựa chọn...</p>
        )}
        {isAssistant && badge && <span className="provider-badge">{badge}</span>}
        {isAssistant && message.citations?.length > 0 && (
          <div className="citation-row">
            {message.citations.map((citation, index) => {
              const page = citation.page_start;
              const label = page
                ? `${citation.file_name || "PDF"} · Trang ${page}`
                : citation.title || "Nguồn web";
              return citation.url && !page ? (
                <a
                  key={`${citation.url}-${index}`}
                  href={citation.url}
                  target="_blank"
                  rel="noreferrer"
                  title={citation.url}
                >
                  {label}
                </a>
              ) : (
                <button
                  key={`${citation.evidence_id || page || "nguon"}-${index}`}
                  onClick={() => page && onCitationClick?.(page)}
                  title={page ? `Đi tới trang ${page}` : label}
                >
                  {label}
                </button>
              );
            })}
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
