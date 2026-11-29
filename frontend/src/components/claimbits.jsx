import React from "react";
import { fmtDate, inr } from "../api.js";
import { ScanSnippet } from "./bits.jsx";

const DOC_LABELS = { claim_form: "Claim form", policy_schedule: "Policy schedule or e-card", discharge_summary: "Discharge summary",
  hospital_bill: "Itemised hospital bill", payment_receipt: "Payment receipt", lab_report: "Lab and test reports", prescription: "Prescriptions" };
export const REQUIRED = ["claim_form", "policy_schedule", "discharge_summary", "hospital_bill", "payment_receipt"];
const PAPER = { claim_form: "claim form", policy_schedule: "policy schedule", discharge_summary: "discharge summary", hospital_bill: "bill",
  payment_receipt: "receipt", lab_report: "lab report", prescription: "prescription" };

export const findings = (r) => (r?.checks || []).filter((c) => c.status !== "pass").sort((a, b) => (a.status === "fail" ? -1 : 1) - (b.status === "fail" ? -1 : 1) || b.hard - a.hard);
export const blocking = (r) => (r?.checks || []).some((c) => c.hard && c.status === "fail");

/** One finding: a plain sentence, the evidence on the scans, and whether it blocks approval. */
export function Finding({ check, docs, onOpen, snippets = true }) {
  const byId = Object.fromEntries((docs || []).map((d) => [d.id, d]));
  const seen = new Set();
  const ev = (check.evidence || []).filter((e) => e.box && byId[e.document_id]?.width && !seen.has(`${e.document_id}`) && seen.add(`${e.document_id}`)).slice(0, 2);
  const fail = check.status === "fail";
  return (
    <div style={{ padding: "20px 0", borderBottom: "1px solid var(--line)" }}>
      <div className="spread" style={{ alignItems: "flex-start" }}>
        <h3 style={{ fontSize: 19, color: fail ? "var(--red)" : "var(--text)" }}>{check.title}</h3>
        <span className={`pill ${fail ? "crit" : "warn"}`}>{check.hard && fail ? "Blocks approval" : fail ? "Problem" : "Check"}</span>
      </div>
      <p className="muted" style={{ marginTop: 6, maxWidth: "48em" }}>{check.detail}</p>
      {snippets && ev.length > 0 && (
        <div style={{ display: "grid", gridTemplateColumns: `repeat(${ev.length}, minmax(0, 1fr))`, gap: 22, marginTop: 16 }}>
          {ev.map((e, i) => {
            const d = byId[e.document_id];
            return <ScanSnippet key={i} docId={d.id} box={e.box} width={d.width} height={d.height} tilt={i % 2 ? 0.8 : -1}
              caption={`${DOC_LABELS[d.doc_type] || "Scan"}${e.value != null && e.value !== "" ? `: ${e.value}` : ""}`} onClick={() => onOpen && onOpen(e)} />;
          })}
        </div>
      )}
      {(!snippets || !ev.length) && onOpen && check.evidence?.some((e) => e.document_id) && (
        <div className="row small" style={{ marginTop: 8, gap: 16 }}>
          {[...new Map(check.evidence.filter((e) => e.document_id).map((e) => [e.document_id, e])).values()].slice(0, 3).map((e) => (
            <button key={e.document_id} className="link small" onClick={() => onOpen(e)}>See the {PAPER[e.doc_type] || "scan"}</button>
          ))}
        </div>
      )}
    </div>
  );
}

export function Passed({ result }) {
  const ok = (result?.checks || []).filter((c) => c.status === "pass");
  if (!ok.length) return null;
  return (
    <div className="ruled">
      {ok.map((c) => (
        <div key={c.id} style={{ justifyContent: "flex-start", gap: 12 }}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--ok)" strokeWidth="3" aria-hidden="true" style={{ flex: "0 0 16px" }}><path d="M4 12.5l5 5L20 6.5" /></svg>
          <span>{c.title}</span>
        </div>
      ))}
    </div>
  );
}

const pretty = (label) => label
  .replace(/^Hospital bill \(gross\)/, "Hospital bill")
  .replace(/^Non-payable items \(IRDAI list\): /, "Not payable under IRDAI rules: ")
  .replace(/^Room rent above limit \+ proportionate deduction \((\d+%) of associated charges\)/, "Room above the policy's cap, so room-linked charges are cut by $1");

export function Money({ result, compact }) {
  if (!result) return null;
  const a = result.admissible;
  return (
    <table className="money" style={{ width: "100%", borderCollapse: "collapse", fontSize: compact ? 14.5 : 16, borderTop: "1.5px solid var(--text)", marginTop: 12 }}>
      <tbody>
        {a.lines.map((l, i) => (
          <tr key={i} className={l.amount < 0 ? "minus" : ""}>
            <td style={{ fontWeight: i === 0 ? 700 : 400 }}>{pretty(l.label)}</td>
            <td style={{ fontWeight: i === 0 ? 700 : 500 }}>{l.amount < 0 ? "− " : ""}{inr(Math.abs(l.amount))}</td>
          </tr>
        ))}
        <tr className="total"><td>Payable</td><td style={{ color: "var(--green)" }}>{inr(a.amount)}</td></tr>
      </tbody>
    </table>
  );
}

export function Checklist({ docs }) {
  const processing = docs.filter((d) => ["queued", "ocr_running", "extracting"].includes(d.status)).length;
  return (
    <div className="ruled">
      {[...REQUIRED, "lab_report", "prescription"].map((t) => {
        const have = docs.some((x) => x.doc_type === t);
        const req = REQUIRED.includes(t);
        return (
          <div key={t}>
            <span>{DOC_LABELS[t]}{!req && <span className="muted small"> (if you have them)</span>}</span>
            {have ? <span style={{ color: "var(--ok)", fontWeight: 600 }}>Received</span>
              : req ? <span style={{ color: "var(--amber)", fontWeight: 700 }}>Missing</span> : <span className="muted">-</span>}
          </div>
        );
      })}
      {processing > 0 && <div className="muted" style={{ borderBottom: 0 }}>Reading {processing} {processing === 1 ? "paper" : "papers"} now</div>}
    </div>
  );
}

const STEP = { draft: "Started", incomplete: "Checked, papers missing", under_review: "Checked and sent to the insurer", docs_requested: "Insurer asked for a paper",
  approved: "Approved", rejected: "Rejected" };

export function History({ events }) {
  return (
    <div className="ruled">
      {[...events].reverse().map((e, i) => (
        <div key={i} style={{ alignItems: "flex-start" }}>
          <span><b>{STEP[e.status] || e.status}</b>{e.note && <span className="muted small" style={{ display: "block", marginTop: 2 }}>{e.note}</span>}</span>
          <span className="muted small" style={{ textAlign: "right", whiteSpace: "nowrap" }}>{fmtDate(e.at)}<span style={{ display: "block" }}>{e.by}</span></span>
        </div>
      ))}
    </div>
  );
}

/** The score, explained in words instead of a gauge. */
export function ScoreWords({ claim }) {
  const r = claim.result;
  if (!r) return null;
  const f = findings(r);
  const fails = f.filter((c) => c.status === "fail").length;
  const warns = f.length - fails;
  const parts = [["documents", "Papers", 30], ["consistency", "Papers agree", 30], ["extraction", "Reading quality", 20], ["policy", "Policy rules", 20]];
  return (
    <div>
      <div className="row" style={{ alignItems: "baseline", gap: 12 }}>
        <b style={{ fontSize: 34, letterSpacing: "-.03em" }}>{claim.score}</b><span className="muted">out of 100</span>
      </div>
      <p className="muted small" style={{ marginTop: 4 }}>
        {fails ? `${fails} ${fails === 1 ? "check failed" : "checks failed"}` : "No checks failed"}{warns ? `, ${warns} to look at` : ""}. Below 80 always goes to a person.
      </p>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 1fr))", gap: 14, marginTop: 14 }}>
        {parts.map(([k, l, max]) => {
          const v = r.parts[k] / max;
          return (
            <div key={k}>
              <div className="tiny muted">{l}</div>
              <div className="bar" style={{ marginTop: 6 }}><div style={{ width: `${v * 100}%`, background: v >= 0.85 ? "var(--ok)" : v >= 0.6 ? "var(--amber-pen)" : "var(--red-pen)" }} /></div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
