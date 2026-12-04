// Thin fetch wrapper: JWT from localStorage, JSON in/out, readable errors.
const KEY = "mediscan_token";

export const token = {
  get: () => { try { return localStorage.getItem(KEY); } catch { return null; } },
  set: (t) => { try { t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY); } catch { /* private mode */ } },
};

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

async function request(method, path, body, opts = {}) {
  const headers = {};
  const t = token.get();
  if (t) headers.Authorization = `Bearer ${t}`;
  let payload = body;
  if (body && !(body instanceof FormData) && !(body instanceof URLSearchParams)) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const res = await fetch(path, { method, headers, body: payload });
  if (res.status === 401 && !opts.noRedirect) {
    token.set(null);
    window.location.href = "/login";
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : j.detail?.message || JSON.stringify(j.detail);
    } catch { /* not json */ }
    throw new ApiError(res.status, msg);
  }
  if (opts.blob) return res.blob();
  return res.status === 204 ? null : res.json();
}

export const api = {
  get: (p) => request("GET", p),
  post: (p, b) => request("POST", p, b),
  patch: (p, b) => request("PATCH", p, b),
  del: (p) => request("DELETE", p),
  blob: (p) => request("GET", p, null, { blob: true }),
  login: async (email, password) => {
    const form = new URLSearchParams({ username: email, password });
    const r = await request("POST", "/api/auth/login", form, { noRedirect: true });
    token.set(r.access_token);
    return r;
  },
};

// SHA-256 of a file, computed in the browser before upload so the server can reject a file that changed on
// the way. crypto.subtle exists only on https:// and localhost; elsewhere this returns null and the server
// just hashes what arrived.
export async function sha256Hex(file) {
  try {
    if (!window.crypto?.subtle) return null;
    const h = await window.crypto.subtle.digest("SHA-256", await file.arrayBuffer());
    return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
  } catch { return null; }
}

export function liveEvents(onEvent) {
  const t = token.get();
  if (!t) return () => {};
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  let ws;
  let closed = false;
  const open = () => {
    ws = new WebSocket(`${proto}://${window.location.host}/api/ws?token=${encodeURIComponent(t)}`);
    ws.onmessage = (m) => { try { onEvent(JSON.parse(m.data)); } catch { /* ignore */ } };
    ws.onclose = () => { if (!closed) setTimeout(open, 3000); };
  };
  open();
  return () => { closed = true; ws && ws.close(); };
}

export const inr = (n) => (n == null ? "-" : "₹" + Math.round(n).toLocaleString("en-IN"));
export const pct = (n) => (n == null ? "-" : `${Math.round(n * 100)}%`);
export const fmtDate = (s) => {
  if (!s) return "-";
  const d = new Date(s);
  return isNaN(d) ? s : d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
};
export const ago = (s) => {
  if (!s) return "-";
  const m = Math.round((Date.now() - new Date(s)) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  return `${Math.round(h / 24)} d ago`;
};
export const DOC_TITLES = {
  patient_encounter_form: "Patient encounter form", encounter_form_child: "Child encounter form",
  claim_form: "Claim form", policy_schedule: "Policy schedule", payment_receipt: "Payment receipt",
  hospital_bill: "Hospital bill", discharge_summary: "Discharge summary", lab_report: "Lab report",
  intake: "Intake form", prescription: "Prescription", medical_certificate: "Medical certificate",
  vaccination_card: "Vaccination card", unknown: "Unknown document",
};
export const STATUS_LABEL = {
  queued: "Queued", ocr_running: "Reading", extracting: "Extracting", needs_review: "To check",
  approved: "Signed off", failed: "Couldn't read",
  draft: "Draft", incomplete: "Papers missing", under_review: "With the insurer", docs_requested: "Paper requested",
  rejected: "Rejected", claim_approved: "Approved",
};
