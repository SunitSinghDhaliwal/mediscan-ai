import React, { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, DOC_TITLES, fmtDate, inr, liveEvents } from "../api.js";
import { Loading, StatusPill, scoreColor } from "../components/bits.jsx";
import { blocking, findings, Finding, History, Money, Passed, ScoreWords } from "../components/claimbits.jsx";

function Queue({ title, lede, statuses, empty }) {
  const nav = useNavigate();
  const [claims, setClaims] = useState(null);
  const load = () => api.get("/api/claims").then(setClaims);
  useEffect(() => { load(); return liveEvents((e) => e.type === "claim" && load()); }, []);
  const list = useMemo(() => (claims || []).filter((c) => statuses.includes(c.status))
    .sort((a, b) => (b.flagged - a.flagged) || (a.score ?? 0) - (b.score ?? 0)), [claims]);
  if (!claims) return <Loading />;
  const flagged = list.filter((c) => c.flagged).length;
  const total = list.reduce((s, c) => s + (c.approved_amount ?? c.admissible_amount ?? 0), 0);
  return (
    <>
      <div className="head">
        <div>
          <h1>{title}</h1>
          <p className="lede">{lede(list.length, flagged)}</p>
        </div>
        {list.length > 0 && <div style={{ textAlign: "right" }}><div className="muted">{statuses.includes("under_review") ? "Payable if all approved" : "Paid out"}</div><div className="big-money" style={{ fontSize: 44 }}>{inr(total)}</div></div>}
      </div>
      <div className="table-wrap">
        <table className="list" style={{ minWidth: 860 }}>
          <thead><tr><th>Claim</th><th>Patient and stay</th><th>Checks</th><th style={{ textAlign: "right" }}>Claimed</th><th style={{ textAlign: "right" }}>Payable</th><th>{statuses.includes("under_review") ? "Sent" : "Decided"}</th></tr></thead>
          <tbody>
            {list.map((c) => (
              <tr key={c.id} className="click" onClick={() => nav(`/review/claims/${c.id}`)}>
                <td><Link to={`/review/claims/${c.id}`} onClick={(e) => e.stopPropagation()} style={{ fontWeight: 700, textDecoration: "none" }}>{c.claim_no}</Link>
                  <div className="tiny muted">{c.insurer || ""}</div></td>
                <td><b style={{ fontWeight: 600 }}>{c.patient_name}</b><div className="tiny muted">{c.title}</div></td>
                <td>{statuses.includes("under_review")
                  ? <span style={{ color: scoreColor(c.score), fontWeight: 700 }}>{c.score}<span className="muted" style={{ fontWeight: 400 }}> / 100</span>{c.flagged && <span className="pill crit" style={{ marginLeft: 10 }}>Flagged</span>}</span>
                  : <StatusPill status={c.status} claim />}</td>
                <td style={{ textAlign: "right" }}>{inr(c.claimed_amount)}</td>
                <td style={{ textAlign: "right", fontWeight: 700 }}>{inr(c.approved_amount ?? c.admissible_amount)}</td>
                <td className="muted small">{fmtDate(c.decided_at || c.submitted_at)}</td>
              </tr>
            ))}
            {list.length === 0 && <tr><td colSpan={6} className="muted" style={{ padding: "28px 0" }}>{empty}</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}

export const Decided = () => (
  <Queue title="Decided claims" statuses={["approved", "rejected", "docs_requested"]} empty="No decisions yet."
    lede={(n) => `${n} ${n === 1 ? "claim" : "claims"} decided or waiting on the hospital for a paper.`} />
);

const PAPER_FOR = { claim_form: "claim form", policy_schedule: "policy schedule", discharge_summary: "discharge summary",
  hospital_bill: "itemised hospital bill", payment_receipt: "payment receipt" };

function draftNote(kind, c) {
  const f = findings(c.result);
  const fail = f.find((x) => x.status === "fail");
  const first = c.patient_name?.split(" ")[0];
  if (kind === "request_docs") {
    const miss = (c.result?.summary?.documents_missing || []);
    if (miss.length) return `Please send the ${miss.join(", ").toLowerCase()} for ${c.patient_name}.`;
    return fail ? `Please send a paper that settles this for ${c.patient_name}: ${fail.title.replace(/\.$/, "").toLowerCase()}.` : `Please send the remaining papers for ${first}'s claim.`;
  }
  if (kind === "reject") return fail ? `${fail.title}. ${fail.detail}` : "";
  return f.length ? `Checked: ${f.map((x) => x.title.replace(/\.$/, "").toLowerCase()).join("; ")}. Payable as calculated.` : "";
}

export default function ReviewerClaim() {
  const { id } = useParams();
  const nav = useNavigate();
  const [c, setC] = useState(null);
  const [kind, setKind] = useState(null);
  const [note, setNote] = useState("");
  const [amount, setAmount] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!id) return undefined;
    setC(null); setKind(null); setErr("");
    const load = () => api.get(`/api/claims/${id}`).then((x) => {
      setC(x);
      setKind((k) => k || (x.result && x.result.admissible.amount <= 0 ? "reject" : blocking(x.result) ? "request_docs" : "approve"));
    }).catch((e) => setErr(e.message));
    load();
    return liveEvents((e) => e.type === "claim" && String(e.id) === id && load());
  }, [id]);
  useEffect(() => { if (c && kind) { setNote(draftNote(kind, c)); setAmount(String(Math.round(c.admissible_amount ?? 0))); } }, [kind, c?.id]);

  if (!id) return <Queue title="Claims to decide" statuses={["under_review"]} empty="Nothing waiting. Checked claims arrive here as soon as they're sent."
    lede={(n, fl) => (n ? `${n} ${n === 1 ? "claim has" : "claims have"} been checked and need${n === 1 ? "s" : ""} your decision. ${fl ? `${fl} ${fl === 1 ? "is" : "are"} flagged and need${fl === 1 ? "s" : ""} a written reason.` : "None are flagged."}` : "Nothing waiting for you.")} />;
  if (err && !c) return <div className="notice crit">{err}</div>;
  if (!c) return <Loading />;
  const r = c.result;
  const s = r?.summary || {};
  const f = findings(r);
  const docs = c.documents_list;
  const decide = async () => {
    setBusy(true); setErr("");
    try {
      await api.post(`/api/claims/${id}/decision`, { decision: kind, note, approved_amount: kind === "approve" ? Number(amount) : null });
      nav("/review/claims");
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const needNote = c.flagged || kind !== "approve";

  return (
    <>
      <div className="crumbs"><Link to={c.status === "under_review" ? "/review/claims" : "/review/decided"}>{c.status === "under_review" ? "Claims to decide" : "Decided claims"}</Link> / {c.claim_no}</div>
      <div className="head">
        <div>
          <h1>{c.patient_name}</h1>
          <p className="lede">{[c.title, s.hospital, s.admitted && `${fmtDate(s.admitted)} to ${fmtDate(s.discharged)}`].filter(Boolean).join(", ")}.{" "}
            {[s.insurer, s.policy_no && `policy ${s.policy_no}`, c.claim_type === "cashless" ? "Cashless" : "Reimbursement"].filter(Boolean).join(", ")}.</p>
        </div>
        {r && (
          <div style={{ textAlign: "right" }}>
            <div className="muted">{c.status === "approved" ? "Approved" : "Payable if approved"}</div>
            <div className="big-money">{inr(c.status === "approved" ? c.approved_amount : r.admissible.amount)}</div>
            <div className="muted">of {inr(r.admissible.claimed ?? r.admissible.billed)} claimed</div>
          </div>
        )}
      </div>
      {c.status !== "under_review" && (
        <div className={`notice ${c.status === "approved" ? "ok" : c.status === "rejected" ? "crit" : "warn"}`}>
          <b><StatusPill status={c.status} claim /></b>&nbsp; {c.reviewer && `by ${c.reviewer}`}{c.decision_note && `: ${c.decision_note}`}
        </div>
      )}

      <div className="grid-2">
        <div className="stack">
          {r && (
            <section className="panel">
              <h2>{f.length === 0 ? "Every check passed" : blocking(r) ? `${f.filter((x) => x.status === "fail").length === 1 ? "One thing" : "Some things"} to settle before you approve` : "Worth a look before you approve"}</h2>
              {f.length === 0 && <p className="muted" style={{ marginTop: 6 }}>Papers agree with each other and with the policy. The payable amount below follows the policy wording.</p>}
              {f.map((x) => <Finding key={x.id} check={x} docs={docs} onOpen={(e) => nav(`/documents/${e.document_id}`)} />)}
            </section>
          )}
          {r && <section className="panel"><h2>How the bill becomes the payable amount</h2><Money result={r} /></section>}
          {r && (
            <section className="grid-2 even" style={{ gap: 28 }}>
              <div><h2>Everything else checks out</h2><Passed result={r} /></div>
              <div><h2>Score</h2><div style={{ marginTop: 12 }}><ScoreWords claim={c} /></div></div>
            </section>
          )}
        </div>

        <aside className="stack">
          {c.can_decide && (
            <section className="panel green" aria-label="Your decision">
              <h2>Your decision</h2>
              <div className="stack tight" style={{ marginTop: 16, gap: 8 }} role="radiogroup">
                {[["approve", `Approve ${inr(c.admissible_amount)}`], ["request_docs", "Ask the hospital for a paper"], ["reject", "Reject"]].map(([k, l]) => (
                  <label key={k} className={`choice ${kind === k ? "on" : ""}`}><input type="radio" name="d" checked={kind === k} onChange={() => setKind(k)} /> {l}</label>
                ))}
              </div>
              {kind === "approve" && (
                <label className="field" style={{ marginTop: 16 }}>Amount to approve, in rupees
                  <input inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))} /></label>
              )}
              <label className="field" style={{ marginTop: 16 }}>
                {kind === "request_docs" ? "Message to the hospital and patient" : kind === "reject" ? "Reason, sent to the patient" : `Note${needNote ? ", needed because the claim is flagged" : " (optional)"}`}
                <textarea rows={4} value={note} onChange={(e) => setNote(e.target.value)} />
              </label>
              {err && <div className="notice crit" style={{ marginTop: 12 }} role="alert">{err}</div>}
              <button className="light block" style={{ marginTop: 16, height: 48 }} disabled={busy || (needNote && note.trim().length < 5) || (kind === "approve" && !amount)} onClick={decide}>
                {busy ? "Saving" : kind === "approve" ? `Approve ${inr(Number(amount))}` : kind === "reject" ? "Reject the claim" : "Send the request"}
              </button>
              <p className="small" style={{ color: "var(--green-soft)", marginTop: 10, textAlign: "center" }}>The patient is told straight away. Every decision goes in the audit log.</p>
            </section>
          )}
          <section className="panel">
            <h2>Papers in this claim</h2>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 16, marginTop: 16 }}>
              {docs.map((d, i) => {
                const bad = f.some((x) => x.status === "fail" && x.evidence?.some((e) => e.document_id === d.id));
                return (
                  <Link key={d.id} to={`/documents/${d.id}`} style={{ textDecoration: "none", textAlign: "center" }} className="small">
                    <span className="thumb" style={{ display: "block", width: "100%", height: 76, transform: `rotate(${i % 2 ? 1.2 : -1.2}deg)`, outline: bad ? "2px solid var(--red-pen)" : undefined, outlineOffset: 2 }} />
                    <span style={{ display: "block", marginTop: 8 }}>{DOC_TITLES[d.doc_type]}</span>
                  </Link>
                );
              })}
            </div>
            {(s.documents_missing || []).length > 0 && <div className="notice warn small" style={{ marginTop: 16 }}>Missing: {s.documents_missing.join(", ")}</div>}
          </section>
          <section><h2>History</h2><History events={c.events} /></section>
        </aside>
      </div>
    </>
  );
}
