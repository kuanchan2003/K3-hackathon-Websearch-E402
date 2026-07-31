const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export const COURSE_ID = import.meta.env.VITE_COURSE_ID || "course_ai_01";
const USER_ID = import.meta.env.VITE_USER_ID || "demo_student";

function apiUrl(path) {
  return `${API_BASE_URL}${path}`;
}

function requestHeaders(headers = {}) {
  return {
    "X-User-Id": USER_ID,
    ...headers,
  };
}

async function parseResponse(response) {
  const contentType = response.headers.get("content-type") || "";
  const body = contentType.includes("application/json")
    ? await response.json()
    : await response.text();
  if (!response.ok) {
    const detail = typeof body === "object" ? body?.detail : null;
    const message = Array.isArray(detail)
      ? detail.map((item) => item.msg).filter(Boolean).join("; ")
      : detail;
    throw new Error(message || "Không thể kết nối tới máy chủ.");
  }
  return body;
}

export async function healthCheck(signal) {
  const response = await fetch(apiUrl("/api/v1/health"), { signal });
  return parseResponse(response);
}

export async function uploadDocument(file) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(
    apiUrl(`/api/v1/courses/${encodeURIComponent(COURSE_ID)}/documents`),
    {
      method: "POST",
      headers: requestHeaders(),
      body: formData,
    },
  );
  return parseResponse(response);
}

export async function listDocuments() {
  const query = new URLSearchParams({ course_id: COURSE_ID });
  const response = await fetch(apiUrl(`/api/v1/documents?${query}`), {
    headers: requestHeaders(),
  });
  const body = await parseResponse(response);
  return body.documents || [];
}

export function getDocumentFileUrl(documentId) {
  const query = new URLSearchParams({ course_id: COURSE_ID });
  return apiUrl(
    `/api/v1/documents/${encodeURIComponent(documentId)}/file?${query}`,
  );
}

export async function getDocumentStatus(documentId) {
  const response = await fetch(
    apiUrl(`/api/v1/documents/${encodeURIComponent(documentId)}/status`),
    { headers: requestHeaders() },
  );
  return parseResponse(response);
}

export async function askTutor(payload, signal) {
  const response = await fetch(apiUrl("/api/v1/tutor/query"), {
    method: "POST",
    headers: requestHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
    signal,
  });
  return parseResponse(response);
}

export async function submitWebConsent(requestId, decision, signal) {
  const response = await fetch(apiUrl("/api/v1/tutor/web-consent"), {
    method: "POST",
    headers: requestHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ request_id: requestId, decision }),
    signal,
  });
  return parseResponse(response);
}
