const state = {
  documents: [],
  activeDocument: null,
  sessionId: `sess_${crypto.randomUUID().replaceAll("-", "").slice(0, 16)}`,
  loading: false,
  fitMode: "FitH",
  modalReturnFocus: null,
};

const elements = {
  documentList: document.querySelector("#documentList"),
  emptyLibrary: document.querySelector("#emptyLibrary"),
  documentCount: document.querySelector("#documentCount"),
  activeFileName: document.querySelector("#activeFileName"),
  activeFileMeta: document.querySelector("#activeFileMeta"),
  pdfViewer: document.querySelector("#pdfViewer"),
  readerPlaceholder: document.querySelector("#readerPlaceholder"),
  pageNumber: document.querySelector("#pageNumber"),
  pageTotal: document.querySelector("#pageTotal"),
  selectedText: document.querySelector("#selectedText"),
  questionInput: document.querySelector("#questionInput"),
  sendButton: document.querySelector("#sendButton"),
  messages: document.querySelector("#messages"),
  contextChip: document.querySelector("#contextChip span:last-child"),
  charCount: document.querySelector("#charCount"),
  aiState: document.querySelector("#aiState"),
  toastRegion: document.querySelector("#toastRegion"),
  metricsModal: document.querySelector("#metricsModal"),
  metricGrid: document.querySelector("#metricGrid"),
  auditList: document.querySelector("#auditList"),
  upload: document.querySelector("#pdfUpload"),
  appShell: document.querySelector(".app-shell"),
};

function escapeHtml(value = "") {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "X-User-Id": "demo_student",
      ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(options.headers || {}),
    },
  });
  let payload;
  try {
    payload = await response.json();
  } catch {
    payload = { detail: "Phản hồi máy chủ không hợp lệ." };
  }
  if (!response.ok) {
    const detail = payload.detail || payload.message;
    const readable = Array.isArray(detail)
      ? detail.map((item) => item.msg || JSON.stringify(item)).join(" · ")
      : detail;
    throw new Error(readable || `HTTP ${response.status}`);
  }
  return payload;
}

function toast(message, type = "success") {
  const node = document.createElement("div");
  node.className = `toast ${type}`;
  node.textContent = message;
  elements.toastRegion.append(node);
  setTimeout(() => node.remove(), 3800);
}

async function loadHealth() {
  try {
    const health = await api("/api/v1/health");
    const label = health.ai_enabled
      ? `OpenRouter · ${health.ai_model}`
      : `Local · ${health.ai_model} chờ key`;
    elements.aiState.querySelector("span:last-child").textContent = label;
    elements.aiState.classList.toggle("offline", !health.ai_enabled);
    elements.aiState.title = health.web_search_enabled
      ? "Web Search khả dụng sau consent"
      : "Web Search đang bị tắt";
  } catch {
    elements.aiState.querySelector("span:last-child").textContent = "API offline";
    elements.aiState.classList.add("offline");
  }
}

async function loadDocuments(selectFirst = true) {
  elements.documentList.innerHTML =
    '<div class="skeleton-card"></div><div class="skeleton-card"></div>';
  try {
    const payload = await api("/api/v1/documents?course_id=course_ai_01");
    state.documents = payload.documents;
    renderDocuments();
    if (selectFirst && state.documents.length && !state.activeDocument) {
      selectDocument(state.documents[0].document_id);
    }
  } catch (error) {
    elements.documentList.innerHTML = "";
    toast(error.message, "error");
  }
}

function renderDocuments() {
  elements.documentCount.textContent = state.documents.length;
  elements.emptyLibrary.classList.toggle("hidden", state.documents.length > 0);
  elements.documentList.classList.toggle("hidden", state.documents.length === 0);
  elements.documentList.innerHTML = state.documents
    .map((documentItem) => {
      const active = state.activeDocument?.document_id === documentItem.document_id;
      const partial = documentItem.extraction_status !== "EXTRACTED";
      const quality = Math.round((documentItem.quality_score || 0) * 100);
      return `
        <button class="document-card ${active ? "active" : ""}"
          data-document-id="${escapeHtml(documentItem.document_id)}">
          <span class="document-type">PDF</span>
          <span class="document-copy">
            <strong>${escapeHtml(documentItem.file_name)}</strong>
            <small class="status-line">
              <i class="status-dot ${partial ? "partial" : ""}"></i>
              ${documentItem.page_count} trang · ${quality}% chất lượng
            </small>
          </span>
        </button>`;
    })
    .join("");
  elements.documentList.querySelectorAll(".document-card").forEach((button) => {
    button.addEventListener("click", () => selectDocument(button.dataset.documentId));
  });
}

function selectDocument(documentId) {
  const previousId = state.activeDocument?.document_id;
  state.activeDocument = state.documents.find((item) => item.document_id === documentId);
  if (!state.activeDocument) return;
  if (previousId && previousId !== state.activeDocument.document_id) {
    elements.selectedText.value = "";
  }
  elements.activeFileName.textContent = state.activeDocument.file_name;
  elements.activeFileMeta.textContent =
    `${state.activeDocument.pdf_type || "PDF"} · ` +
    `${state.activeDocument.indexed_chunks} chunks · ` +
    `v${state.activeDocument.file_version}`;
  elements.pageTotal.textContent = state.activeDocument.page_count;
  elements.pageNumber.max = state.activeDocument.page_count;
  elements.pageNumber.value = 1;
  elements.contextChip.textContent = `${state.activeDocument.file_name} · trang 1`;
  updatePdfPage();
  elements.pdfViewer.classList.remove("hidden");
  elements.readerPlaceholder.classList.add("hidden");
  renderDocuments();
}

function currentPage() {
  if (!state.activeDocument) return 1;
  return Math.min(
    Math.max(Number(elements.pageNumber.value) || 1, 1),
    state.activeDocument.page_count,
  );
}

function updatePdfPage() {
  if (!state.activeDocument) return;
  const page = currentPage();
  elements.pageNumber.value = page;
  elements.pdfViewer.src =
    `/api/v1/documents/${encodeURIComponent(state.activeDocument.document_id)}/file` +
    `?course_id=course_ai_01#page=${page}&view=${state.fitMode}`;
  elements.contextChip.textContent = `${state.activeDocument.file_name} · trang ${page}`;
}

function appendUserMessage(text) {
  const article = document.createElement("article");
  article.className = "message user-message";
  article.innerHTML = `
    <div class="message-body">
      <p class="message-label">BẠN</p>
      <div class="bubble"><p>${escapeHtml(text)}</p></div>
    </div>`;
  elements.messages.append(article);
  scrollMessages();
}

function showTyping() {
  const node = document.createElement("article");
  node.id = "typingIndicator";
  node.className = "message tutor-message typing-indicator";
  node.innerHTML = `
    <div class="message-avatar">V</div>
    <div class="message-body">
      <p class="message-label">VLEARN TUTOR</p>
      <div class="bubble"><i></i><i></i><i></i></div>
    </div>`;
  elements.messages.append(node);
  scrollMessages();
}

function removeTyping() {
  document.querySelector("#typingIndicator")?.remove();
}

function citationHtml(citation) {
  if (citation.source_type === "web") {
    return `<a class="citation-link web" href="${escapeHtml(citation.url)}"
      target="_blank" rel="noopener noreferrer">↗ ${escapeHtml(citation.title || "Nguồn web")}</a>`;
  }
  const pages =
    citation.page_start === citation.page_end
      ? `trang ${citation.page_start}`
      : `trang ${citation.page_start}–${citation.page_end}`;
  return `<button class="citation-link local-citation"
    data-page="${citation.page_start}" data-document-id="${escapeHtml(citation.document_id)}">
    PDF · ${escapeHtml(citation.file_name)}, ${pages}
  </button>`;
}

function renderAnswer(payload) {
  const answer =
    payload.answer ||
    payload.local_answer ||
    payload.message ||
    "Không có nội dung phản hồi.";
  const partial = payload.status !== "answered" || payload.answer_mode === "local_limited";
  const errorMessage =
    payload.status !== "answered" && payload.message && payload.message !== answer
      ? `<div class="response-notice">${escapeHtml(payload.message)}</div>`
      : "";
  const missingDetails = (payload.missing_information || []).length
    ? `<div class="response-notice">Còn thiếu: ${escapeHtml(payload.missing_information.join(", "))}</div>`
    : "";
  const affectedDetails = (payload.affected_pages || []).length
    ? `<div class="response-notice">Trang cần xử lý lại: ${escapeHtml(payload.affected_pages.join(", "))}</div>`
    : "";
  const article = document.createElement("article");
  article.className = "message tutor-message";
  const citations = (payload.citations || []).map(citationHtml).join("");
  const trace = (payload.trace || [])
    .map((item) => `<li>${escapeHtml(item.stage)} — ${escapeHtml(item.status)}</li>`)
    .join("");
  const consent =
    payload.status === "consent_required"
      ? `
        <div class="consent-card" data-request-id="${escapeHtml(payload.request_id)}">
          <strong>Mở rộng ra nguồn bên ngoài?</strong>
          <p>${escapeHtml(payload.consent_message)}</p>
          <div class="consent-actions">
            <button class="deny-button">Chỉ dùng PDF</button>
            <button class="allow-button">Cho phép tìm web</button>
          </div>
        </div>`
      : "";
  article.innerHTML = `
    <div class="message-avatar">V</div>
    <div class="message-body">
      <p class="message-label">VLEARN TUTOR · ${escapeHtml(payload.ai_mode || "LOCAL")}</p>
      <div class="bubble">
        <span class="answer-status ${partial ? "partial" : ""}">
          ${escapeHtml(payload.scope_status || payload.status)} · ${escapeHtml(payload.status)}
          ${payload.local_confidence != null ? ` · ${Math.round(payload.local_confidence * 100)}%` : ""}
        </span>
        <div class="answer-text">${escapeHtml(answer)}</div>
        ${errorMessage}
        ${missingDetails}
        ${affectedDetails}
        ${citations ? `<div class="citation-list">${citations}</div>` : ""}
        ${consent}
        ${
          trace
            ? `<details class="trace-details"><summary>Xem trace xử lý</summary><ol>${trace}</ol></details>`
            : ""
        }
      </div>
    </div>`;
  elements.messages.append(article);
  article.querySelectorAll(".local-citation").forEach((button) => {
    button.addEventListener("click", () => {
      if (button.dataset.documentId !== state.activeDocument?.document_id) {
        selectDocument(button.dataset.documentId);
      }
      elements.pageNumber.value = button.dataset.page;
      updatePdfPage();
    });
  });
  article.querySelector(".allow-button")?.addEventListener("click", (event) => {
    submitConsent(payload.request_id, "granted", event.currentTarget.closest(".consent-card"));
  });
  article.querySelector(".deny-button")?.addEventListener("click", (event) => {
    submitConsent(payload.request_id, "denied", event.currentTarget.closest(".consent-card"));
  });
  scrollMessages();
}

async function submitConsent(requestId, decision, card) {
  card.querySelectorAll("button").forEach((button) => (button.disabled = true));
  const note = document.createElement("p");
  note.textContent = decision === "granted" ? "Đang tìm nguồn đáng tin cậy…" : "Đã giữ chế độ local.";
  card.append(note);
  if (decision === "granted") showTyping();
  try {
    const payload = await api("/api/v1/tutor/web-consent", {
      method: "POST",
      body: JSON.stringify({ request_id: requestId, decision }),
    });
    removeTyping();
    if (decision === "denied") {
      card.innerHTML = `
        <strong>Đã giữ chế độ chỉ dùng PDF</strong>
        <p>Không có Web Search nào được thực hiện cho câu hỏi này.</p>`;
    } else {
      card.remove();
      renderAnswer(payload);
    }
  } catch (error) {
    removeTyping();
    card.querySelectorAll("button").forEach((button) => (button.disabled = false));
    toast(error.message, "error");
  }
}

async function sendQuestion(prefill = null) {
  if (state.loading) return;
  const question = (prefill ?? elements.questionInput.value).trim();
  if (!question) return;
  if (!state.activeDocument) {
    toast("Hãy chọn hoặc tải một PDF trước khi đặt câu hỏi.", "error");
    return;
  }
  state.loading = true;
  elements.sendButton.disabled = true;
  appendUserMessage(question);
  elements.questionInput.value = "";
  updateCharCount();
  showTyping();
  try {
    const payload = await api("/api/v1/tutor/query", {
      method: "POST",
      body: JSON.stringify({
        session_id: state.sessionId,
        course_id: "course_ai_01",
        module_id: state.activeDocument.module_id,
        lesson_id: state.activeDocument.lesson_id,
        document_id: state.activeDocument.document_id,
        page_number: currentPage(),
        selected_text: elements.selectedText.value.trim() || null,
        message: question,
        web_search: false,
      }),
    });
    removeTyping();
    renderAnswer(payload);
  } catch (error) {
    removeTyping();
    renderAnswer({
      status: "system_error",
      scope_status: "SYSTEM_ERROR",
      message: error.message,
      ai_mode: "error",
    });
  } finally {
    state.loading = false;
    elements.sendButton.disabled = false;
    elements.questionInput.focus();
  }
}

function scrollMessages() {
  requestAnimationFrame(() => {
    elements.messages.scrollTop = elements.messages.scrollHeight;
  });
}

function updateCharCount() {
  elements.charCount.textContent = `${elements.questionInput.value.length} / 5000`;
}

async function uploadPdf(file) {
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    toast("Vui lòng chọn đúng file PDF.", "error");
    return;
  }
  const form = new FormData();
  form.append("file", file);
  form.append("lesson_id", "uploaded-materials");
  form.append("module_id", "ai-thuc-chien");
  form.append("is_official_course_content", "true");
  toast(`Đang trích xuất và index ${file.name}…`);
  try {
    const result = await api("/api/v1/courses/course_ai_01/documents", {
      method: "POST",
      body: form,
    });
    toast(`Đã index ${result.indexed_chunks} chunks từ ${result.page_count} trang.`);
    state.activeDocument = null;
    await loadDocuments(true);
  } catch (error) {
    toast(error.message, "error");
  } finally {
    elements.upload.value = "";
  }
}

async function seedDemo() {
  const button = document.querySelector("#seedButton");
  button.disabled = true;
  button.textContent = "Đang xử lý PDF…";
  try {
    const payload = await api("/api/v1/demo/seed", { method: "POST" });
    toast(`Đã nạp ${payload.documents.length} tài liệu mẫu.`);
    await loadDocuments(true);
  } catch (error) {
    toast(error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = "Nạp slide mẫu";
  }
}

async function openMetrics() {
  state.modalReturnFocus = document.activeElement;
  elements.metricsModal.classList.remove("hidden");
  elements.appShell.inert = true;
  document.querySelector("#closeMetrics").focus();
  elements.metricGrid.innerHTML = '<div class="skeleton-card"></div>';
  try {
    const [metrics, audit] = await Promise.all([
      api("/api/v1/metrics"),
      api("/api/v1/audit?limit=20"),
    ]);
    const cards = [
      ["Tài liệu", metrics.documents],
      ["Chunks", metrics.chunks],
      ["Câu hỏi", metrics.requests],
      ["Consent web", metrics.consents_granted],
    ];
    elements.metricGrid.innerHTML = cards
      .map(([label, value]) => `<div class="metric-card"><strong>${value}</strong><span>${label}</span></div>`)
      .join("");
    elements.auditList.innerHTML =
      audit.events
        .map(
          (event) => `
          <div class="audit-event">
            <b>${escapeHtml(event.event_type)}</b>
            <code>${escapeHtml(event.stage)} · ${escapeHtml(event.request_id || "system")}</code>
            <span>${escapeHtml(event.status)}</span>
          </div>`,
        )
        .join("") || '<p class="empty-copy">Chưa có sự kiện.</p>';
  } catch (error) {
    elements.auditList.textContent = error.message;
  }
}

function closeMetrics() {
  elements.metricsModal.classList.add("hidden");
  elements.appShell.inert = false;
  state.modalReturnFocus?.focus?.();
}

document.querySelector("#refreshButton").addEventListener("click", () => loadDocuments(false));
document.querySelector("#seedButton").addEventListener("click", seedDemo);
elements.upload.addEventListener("change", () => uploadPdf(elements.upload.files[0]));
document.querySelector(".upload-button").addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    elements.upload.click();
  }
});
document.querySelector("#previousPage").addEventListener("click", () => {
  elements.pageNumber.value = currentPage() - 1;
  updatePdfPage();
});
document.querySelector("#nextPage").addEventListener("click", () => {
  elements.pageNumber.value = currentPage() + 1;
  updatePdfPage();
});
elements.pageNumber.addEventListener("change", updatePdfPage);
document.querySelector("#fitButton").addEventListener("click", () => {
  state.fitMode = "Fit";
  updatePdfPage();
});
document.querySelector("#clearSelection").addEventListener("click", () => {
  elements.selectedText.value = "";
  elements.selectedText.focus();
});
elements.sendButton.addEventListener("click", () => sendQuestion());
elements.questionInput.addEventListener("input", updateCharCount);
elements.questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendQuestion();
  }
});
document.querySelectorAll("#suggestions button").forEach((button) => {
  button.addEventListener("click", () => sendQuestion(button.dataset.question));
});
document.querySelector("#newChatButton").addEventListener("click", () => {
  state.sessionId = `sess_${crypto.randomUUID().replaceAll("-", "").slice(0, 16)}`;
  elements.messages.querySelectorAll(".message:not(.welcome-message), .consent-card").forEach((node) => node.remove());
  document.querySelector("#suggestions").classList.remove("hidden");
  toast("Đã bắt đầu cuộc trò chuyện mới.");
});
document.querySelector("#metricsButton").addEventListener("click", openMetrics);
document.querySelector("#closeMetrics").addEventListener("click", closeMetrics);
elements.metricsModal.addEventListener("click", (event) => {
  if (event.target === elements.metricsModal) closeMetrics();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !elements.metricsModal.classList.contains("hidden")) {
    closeMetrics();
  }
});

loadHealth();
loadDocuments();
