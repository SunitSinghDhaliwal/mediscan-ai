import React, { useEffect, useRef, useState } from "react";
import { api, STATUS_LABEL } from "../api.js";

export function Logo({ size = 24 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 26 26" aria-hidden="true">
      <rect x="3" y="2" width="18" height="22" rx="2" fill="none" stroke="currentColor" strokeWidth="2" />
      <path d="M7 16c2.2-3 3.6 1.6 6-1.2 1.4-1.6 2.6-1 4 .2" stroke="#7FA0FF" strokeWidth="2.2" fill="none" strokeLinecap="round" />
      <path d="M7 8h8" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export const initials = (name = "") => name.replace(/^Dr\.?\s*/, "").split(/\s+/).map((x) => x[0]).slice(0, 2).join("").toUpperCase();

export function Avatar({ name, size = 44, tone = "green" }) {
  const bg = { green: "var(--green)", red: "var(--red-bg)", light: "#fff" }[tone];
  const fg = { green: "#fff", red: "var(--red)", light: "var(--green)" }[tone];
  return (
    <span aria-hidden="true" style={{ width: size, height: size, flex: `0 0 ${size}px`, borderRadius: size / 2, background: bg, color: fg,
      display: "grid", placeItems: "center", fontWeight: 800, fontSize: size * 0.36 }}>{initials(name)}</span>
  );
}

const SEV_WORD = { critical: "Act now", major: "Look at this", moderate: "Look at this", minor: "Note", info: "Note" };

export function Alerts({ alerts, onEvidence, empty = "Nothing to flag from the reviewed papers.", limit }) {
  if (!alerts?.length) return <div className="muted">{empty}</div>;
  const list = limit ? alerts.slice(0, limit) : alerts;
  return (
    <div className="alerts">
      {list.map((a, i) => {
        const docs = [...new Map((a.evidence || []).filter((e) => e.document_id).map((e) => [e.document_id, e])).values()];
        return (
          <div key={i} className={`alert-item ${a.severity}`}>
            <span className="mark" aria-label={SEV_WORD[a.severity]} />
            <div>
              <div className="title">{a.title}</div>
              <div className="detail">{a.detail}</div>
              {onEvidence && docs.length > 0 && (
                <div className="row small" style={{ marginTop: 6, gap: 14 }}>
                  {docs.map((e) => (
                    <button key={e.document_id} className="link small" onClick={() => onEvidence(e.document_id)}>
                      See it on the {DOC_NOUN[e.doc_type] || "scan"}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

export const DOC_NOUN = {
  intake: "intake form", prescription: "prescription", lab_report: "lab report", discharge_summary: "discharge summary",
  patient_encounter_form: "encounter form", encounter_form_child: "encounter form", hospital_bill: "bill", claim_form: "claim form",
  policy_schedule: "policy", payment_receipt: "receipt",
};

export function StatusPill({ status, claim }) {
  const cls = { approved: "ok", needs_review: "warn", failed: "crit", under_review: "ink", incomplete: "warn",
    docs_requested: "warn", rejected: "crit", draft: "info", queued: "info", ocr_running: "ink", extracting: "ink" }[status] || "info";
  return <span className={`pill ${cls}`}>{STATUS_LABEL[claim && status === "approved" ? "claim_approved" : status] || status}</span>;
}

export function ConfPill({ conf }) {
  if (conf == null) return null;
  const cls = conf >= 0.8 ? "ok" : conf >= 0.5 ? "warn" : "crit";
  return <span className={`pill ${cls}`}>{Math.round(conf * 100)}% sure</span>;
}

export function scoreColor(s) {
  if (s == null) return "var(--muted)";
  return s >= 85 ? "var(--ok)" : s >= 70 ? "var(--amber)" : "var(--red)";
}

/* one fetch per scan, shared by every snippet and viewer that shows it */
const pages = new Map();
function pageUrl(docId) {
  if (!pages.has(docId)) {
    pages.set(docId, api.blob(`/api/documents/${docId}/page`).then((b) => URL.createObjectURL(b))
      .catch((e) => { pages.delete(docId); throw e; }));
  }
  return pages.get(docId);
}
export function usePage(docId) {
  const [url, setUrl] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    let live = true;
    setUrl(null); setErr(null);
    if (docId) pageUrl(docId).then((u) => live && setUrl(u)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, [docId]);
  return [url, err];
}

/** A crop of the scanned page around one value, with the value ringed in red pen. */
export function ScanSnippet({ docId, box, width, height, tilt = 0, ring = true, pad = [120, 64], caption, onClick }) {
  const [url] = usePage(docId);
  if (!box || !width || !height) return null;
  const x0 = Math.max(0, box[0] - pad[0]), x1 = Math.min(width, box[2] + pad[0]);
  const y0 = Math.max(0, box[1] - pad[1]), y1 = Math.min(height, box[3] + pad[1]);
  const rw = x1 - x0, rh = y1 - y0;
  const r = { left: ((box[0] - x0) / rw) * 100, top: ((box[1] - y0) / rh) * 100, w: ((box[2] - box[0]) / rw) * 100, h: ((box[3] - box[1]) / rh) * 100 };
  return (
    <figure style={{ margin: 0 }}>
      {caption && <figcaption className="snip-cap">{caption}</figcaption>}
      <div className="paper snip" role={onClick ? "button" : undefined} tabIndex={onClick ? 0 : undefined} onClick={onClick}
        onKeyDown={(e) => onClick && (e.key === "Enter" || e.key === " ") && onClick()}
        style={{ padding: 6, transform: tilt ? `rotate(${tilt}deg)` : undefined, cursor: onClick ? "pointer" : undefined }}>
        <div className="img" style={{ aspectRatio: `${rw} / ${rh}`, backgroundImage: url ? `url(${url})` : undefined, backgroundColor: "#FFFEFA",
          backgroundSize: `${(width / rw) * 100}% auto`,
          backgroundPosition: `${rw >= width ? 0 : (x0 / (width - rw)) * 100}% ${rh >= height ? 0 : (y0 / (height - rh)) * 100}%`, position: "relative" }}>
          {ring && (
            <svg className="ring" style={{ left: `calc(${r.left}% - 12px)`, top: `calc(${r.top}% - 8px)`, width: `calc(${r.w}% + 24px)`, height: `calc(${r.h}% + 16px)` }}
              viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true">
              <path d="M4 17C5 6 40 2 70 3c22 1 28 6 27 13-1 10-40 12-65 10C10 25 1 21 5 11" fill="none" stroke="#D3261C" strokeWidth="2.4"
                vectorEffect="non-scaling-stroke" strokeLinecap="round" />
            </svg>
          )}
        </div>
      </div>
    </figure>
  );
}

/** Whole scanned page with boxes over every value that was read. */
export function DocImage({ docId, width, height, boxes = [], focus, onBox }) {
  const [url, err] = usePage(docId);
  const ref = useRef(null);
  useEffect(() => {
    if (focus && ref.current) {
      const el = ref.current.querySelector(`[data-key="${CSS.escape(focus)}"]`);
      el && el.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }, [focus, url]);
  if (err) return <div className="error">Couldn't load the scan: {err}</div>;
  if (!url) return <div className="viewer" style={{ minHeight: 420, display: "grid", placeItems: "center" }}><span className="muted">Loading the scan</span></div>;
  return (
    <div className="viewer" ref={ref}>
      <div style={{ position: "relative" }}>
        <img src={url} alt="Scanned document" />
        {width && height && boxes.map((b) => b.box && (
          <div key={b.key} data-key={b.key} title={`${b.label}: ${b.value ?? ""}`} role="button" tabIndex={-1}
            className={`box ${b.cls || ""} ${focus === b.key ? "focus" : ""}`}
            onClick={() => onBox && onBox(b.key)}
            style={{ left: `${(b.box[0] / width) * 100}%`, top: `${(b.box[1] / height) * 100}%`,
              width: `${((b.box[2] - b.box[0]) / width) * 100}%`, height: `${((b.box[3] - b.box[1]) / height) * 100}%` }} />
        ))}
      </div>
    </div>
  );
}

export function Loading({ what = "Loading" }) {
  return <div className="muted" style={{ padding: "60px 0" }}>{what}</div>;
}

export function Empty({ title, children }) {
  return (
    <div className="panel tint" style={{ textAlign: "left" }}>
      <h3>{title}</h3>
      {children && <div className="muted" style={{ marginTop: 6 }}>{children}</div>}
    </div>
  );
}

// a multi-page document read by more than one engine is reported as "unlimited + tesseract (...)"
export const engineName = (e) => (e || "-").split(" + ").map((one) => one.replace(" (cached GPU run)", ", saved GPU run")
  .replace(/^tesseract/i, "Tesseract").replace(/^unlimited(-ocr)?/i, "Unlimited-OCR").replace(/^files/, "Prepared text")).join(" + ");
