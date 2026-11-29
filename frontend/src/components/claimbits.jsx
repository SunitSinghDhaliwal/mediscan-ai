import React from "react";
import { fmtDate, inr } from "../api.js";
import { scoreColor } from "./bits.jsx";

const PARTS = [["documents", "Documents", 30], ["consistency", "Consistency", 30], ["extraction", "Extraction", 20], ["policy", "Policy", 20]];
const DOC_LABELS = { claim_form: "Claim form", policy_schedule: "Policy schedule / e-card", discharge_summary: "Discharge summary",
  hospital_bill: "Itemised hospital bill", payment_receipt: "Payment receipt", lab_report: "Lab / investigation reports", prescription: "Prescriptions" };
export const REQUIRED = ["claim_form", "policy_schedule", "discharge_summary", "hospital_bill", "payment_receipt"];

export function ScoreCard({ claim }) {
  const r = claim.result;
  if (!r) return null;
  return (
    <div className="row" style={{ gap: 12 }}>
      <div className="card" style={{ flex: "0 0 170px" }}>
        <div className="small muted">Reliability score</div>
        <div style={{ fontSize: 32, fontWeight: 600, color: scoreColor(claim.score) }}>{claim.score}<span className="small muted" style={{ fontWeight: 400 }}> / 100</span></div>
        <div className="tiny muted">{claim.score >= 70 ? "70+ = routine review" : "below 70 = manual review"}</div>
      </div>
      <div className="card" style={{ flex: "1 1 420px", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 14 }}>
        {PARTS.map(([k, label, max]) => {
          const v = r.parts[k];
          const f = v / max;
          return (
            <div key={k}>
              <div className="small muted">{label}</div>
              <div style={{ fontWeight: 600, fontSize: 16 }}>{Math.round(v * 10) / 10} / {max}</div>
              <div className="bar"><div style={{ width: `${f * 100}%`, background: f >= 0.85 ? "#2E7D4F" : f >= 0.6 ? "#C77A16" : "#B3261E" }} /></div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function Checks({ result, onEvidence, compact }) {
  if (!result) return null;
  const color = { fail: ["var(--crit-bg)", "#5C1410"], warn: ["var(--warn-bg)", "#4A2D00"], pass: ["transparent", "inherit"] };
  const list = compact ? result.checks.filter((c) => c.status !== "pass") : result.checks;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 14 }}>
      {list.map((c) => (
        <div key={c.id} style={{ padding: c.status === "pass" ? "8px 10px" : 10, borderRadius: 8, background: color[c.status][0], color: color[c.status][1],
          borderBottom: c.status === "pass" ? "1px solid var(--line-soft)" : "none" }}>
          <div style={{ fontWeight: c.status === "pass" ? 400 : 600 }}>
            <span className="tiny" style={{ textTransform: "uppercase", letterSpacing: ".05em", marginRight: 8, fontWeight: 600 }}>{c.status}</span>{c.title}
            {c.hard && c.status === "fail" && <span className="pill crit" style={{ marginLeft: 8 }}>blocks approval</span>}
          </div>
          {(c.status !== "pass" || !compact) && <div className="small" style={{ marginTop: 2, color: c.status === "pass" ? "var(--muted)" : "inherit" }}>{c.detail}</div>}
          {onEvidence && c.evidence?.some((e) => e.document_id) && c.status !== "pass" && (
            <div className="tiny" style={{ marginTop: 4 }}>
              {c.evidence.filter((e) => e.document_id).slice(0, 4).map((e, i) => (
                <a key={i} href="#" style={{ color: "inherit", textDecoration: "underline", marginRight: 10 }}
                  onClick={(ev) => { ev.preventDefault(); onEvidence(e); }}>Show {e.label || e.field || "on scan"}</a>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

export function Admissible({ result }) {
  if (!result) return null;
  const a = result.admissible;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 14 }}>
      {a.lines.map((l, i) => (
        <div key={i} style={{ display: "flex", justifyContent: "space-between", gap: 10, color: l.amount < 0 ? "var(--crit)" : undefined }}>
          <span>{l.label}</span><span className="mono" style={{ whiteSpace: "nowrap" }}>{l.amount < 0 ? "-" : ""}{inr(Math.abs(l.amount)).replace("Rs. ", "")}</span>
        </div>
      ))}
      <div style={{ display: "flex", justifyContent: "space-between", borderTop: "1px solid var(--line)", paddingTop: 8, fontWeight: 600 }}>
        <span>Estimated admissible</span><span className="mono">{inr(a.amount)}</span>
      </div>
      <div className="tiny muted">Decision support only - the reviewer decides.</div>
    </div>
  );
}

export function Checklist({ docs }) {
  const have = new Set(docs.map((d) => d.doc_type));
  const processing = docs.filter((d) => ["queued", "ocr_running", "extracting"].includes(d.status)).length;
  return (
    <div style={{ display: "flex", flexDirection: "column", fontSize: 14 }}>
      {[...REQUIRED, "lab_report", "prescription"].map((t) => {
        const d = docs.find((x) => x.doc_type === t);
        return (
          <div key={t} style={{ display: "flex", justifyContent: "space-between", padding: "8px 0", borderBottom: "1px solid var(--line-soft)" }}>
            <span style={{ fontWeight: !have.has(t) && REQUIRED.includes(t) ? 500 : 400 }}>{DOC_LABELS[t]}{!REQUIRED.includes(t) && <span className="tiny muted"> · optional</span>}</span>
            {d ? <span style={{ color: "var(--ok)" }}>Read{d.confidence ? ` · ${Math.round(d.confidence * 100)}%` : ""}</span>
              : <span style={{ color: REQUIRED.includes(t) ? "#8A5300" : "var(--muted)", fontWeight: REQUIRED.includes(t) ? 500 : 400 }}>{REQUIRED.includes(t) ? "Missing" : "-"}</span>}
          </div>
        );
      })}
      {processing > 0 && <div className="small muted" style={{ paddingTop: 8 }}>{processing} document(s) still being read...</div>}
    </div>
  );
}

export function Timeline({ events }) {
  return (
    <div className="timeline">
      {events.map((e, i) => (
        <div key={i} className="t">
          <span className="d" style={{ background: ["rejected", "incomplete", "docs_requested"].includes(e.status) ? "#E8A33D" : e.status === "approved" ? "#2E7D4F" : "var(--ok-strong)" }} />
          <div>
            <div style={{ fontWeight: 500 }}>{e.status.replace("_", " ").replace(/^./, (c) => c.toUpperCase())}{e.score != null ? ` · score ${e.score}` : ""}</div>
            {e.note && <div className="small">{e.note}</div>}
            <div className="tiny muted">{e.by} · {fmtDate(e.at)} {new Date(e.at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</div>
          </div>
        </div>
      ))}
    </div>
  );
}
