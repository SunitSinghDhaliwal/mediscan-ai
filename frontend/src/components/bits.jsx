import React, { useEffect, useRef, useState } from "react";
import { api, STATUS_LABEL } from "../api.js";

const SEV = { critical: "Critical", major: "Major", moderate: "Moderate", minor: "Minor", info: "Info" };

export function Alerts({ alerts, onEvidence, empty = "No alerts." }) {
  if (!alerts?.length) return <div className="muted small">{empty}</div>;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {alerts.map((a, i) => (
        <div key={i} className={`alert ${a.severity}`}>
          <div className="sev">{a.kind === "trend" ? "Trend" : SEV[a.severity]}</div>
          <div style={{ flex: 1 }}>
            <div className="title">{a.title}</div>
            <div className="detail">{a.detail}</div>
            {onEvidence && a.evidence?.some((e) => e.document_id) && (
              <div className="tiny" style={{ marginTop: 6 }}>
                {[...new Set(a.evidence.filter((e) => e.document_id).map((e) => e.document_id))].map((d) => (
                  <a key={d} href="#" onClick={(e) => { e.preventDefault(); onEvidence(d); }} style={{ marginRight: 10, color: "inherit", textDecoration: "underline" }}>
                    Source document #{d}
                  </a>
                ))}
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

export function StatusPill({ status }) {
  const cls = { approved: "ok", needs_review: "warn", failed: "crit", under_review: "accent", incomplete: "warn",
    docs_requested: "warn", rejected: "crit", draft: "info", queued: "info", ocr_running: "accent", extracting: "accent" }[status] || "info";
  return <span className={`pill ${cls}`}>{STATUS_LABEL[status] || status}</span>;
}

export function ConfPill({ conf }) {
  if (conf == null) return null;
  const cls = conf >= 0.8 ? "ok" : conf >= 0.5 ? "warn" : "crit";
  return <span className={`pill ${cls}`}>{Math.round(conf * 100)}%</span>;
}

export function scoreColor(s) {
  if (s == null) return "var(--muted)";
  return s >= 85 ? "#14632F" : s >= 70 ? "#8A5300" : "#9A2A1F";
}

/** Authenticated image of a stored document, with optional boxes drawn over it. */
export function DocImage({ docId, width, height, boxes = [], focus, onBox }) {
  const [url, setUrl] = useState(null);
  const [err, setErr] = useState(null);
  const ref = useRef(null);
  useEffect(() => {
    let u;
    setUrl(null);
    api.blob(`/api/documents/${docId}/page`).then((b) => { u = URL.createObjectURL(b); setUrl(u); }).catch((e) => setErr(e.message));
    return () => u && URL.revokeObjectURL(u);
  }, [docId]);
  useEffect(() => {
    if (focus && ref.current) {
      const el = ref.current.querySelector(`[data-key="${CSS.escape(focus)}"]`);
      el && el.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }, [focus]);
  if (err) return <div className="error">{err}</div>;
  if (!url) return <div className="muted small" style={{ padding: 40 }}>Loading scan...</div>;
  return (
    <div className="viewer" ref={ref}>
      <div style={{ position: "relative" }}>
        <img src={url} alt="Scanned document" />
        {width && height && boxes.map((b) => b.box && (
          <div key={b.key} data-key={b.key} title={`${b.label}: ${b.value ?? ""}`}
            className={`box ${b.cls || ""} ${focus === b.key ? "focus" : ""}`}
            onClick={() => onBox && onBox(b.key)}
            style={{ left: `${(b.box[0] / width) * 100}%`, top: `${(b.box[1] / height) * 100}%`,
              width: `${((b.box[2] - b.box[0]) / width) * 100}%`, height: `${((b.box[3] - b.box[1]) / height) * 100}%` }} />
        ))}
      </div>
    </div>
  );
}

export function Stat({ label, value, hint, color }) {
  return (
    <div className="card stat">
      <div className="label">{label}</div>
      <div className="value" style={color ? { color } : null}>{value}</div>
      {hint && <div className="hint">{hint}</div>}
    </div>
  );
}

export function Loading() {
  return <div className="muted" style={{ padding: 30 }}>Loading...</div>;
}
