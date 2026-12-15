const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export function resolveMediaUrl(pathOrUrl) {
  if (!pathOrUrl) return null;
  if (pathOrUrl.startsWith("http://") || pathOrUrl.startsWith("https://")) {
    return pathOrUrl;
  }
  return `${API_BASE_URL}${pathOrUrl.startsWith("/") ? "" : "/"}${pathOrUrl}`;
}

async function handleJson(res) {
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || err.message || detail;
    } catch {
      // ignore non-JSON body
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function fetchReports({ status = "", priority = "", category = "" } = {}) {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (priority) params.set("priority", priority);
  if (category) params.set("category", category);

  const query = params.toString();
  const url = `${API_BASE_URL}/api/v1/reports${query ? `?${query}` : ""}`;
  return handleJson(await fetch(url));
}

export async function fetchStats() {
  return handleJson(await fetch(`${API_BASE_URL}/api/v1/stats`));
}

export async function createReport(formData) {
  const res = await fetch(`${API_BASE_URL}/api/v1/reports`, {
    method: "POST",
    body: formData
  });
  return handleJson(res);
}

export async function updateReportStatus(reportId, status, resolutionNotes = "") {
  const res = await fetch(`${API_BASE_URL}/api/v1/reports/${encodeURIComponent(reportId)}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      status,
      resolution_notes: resolutionNotes || null
    })
  });
  return handleJson(res);
}

export async function fetchReportVoice(reportId) {
  return handleJson(await fetch(`${API_BASE_URL}/api/v1/reports/${encodeURIComponent(reportId)}/voice`));
}
