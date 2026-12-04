import React, { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, DOC_TITLES, fmtDate, inr, liveEvents, sha256Hex } from "../api.js";
import { useUser } from "../App.jsx";
import { Loading, StatusPill } from "../components/bits.jsx";
import { Checklist, findings, History, Money, Passed, Finding, REQUIRED } from "../components/claimbits.jsx";

const SAYS = {
  draft: "Add the papers from the hospital stay, then send the claim for checking.",
  incomplete: "MediScan checked the claim and some papers are missing. Add them and send it again.",
  under_review: "Checked and with the insurer. You'll get a notification when they decide.",
  docs_requested: "The insurer asked for another paper. Add it and send the claim again.",
  approved: "Approved by the insurer.",
  rejected: "Rejected by the insurer.",
};

export default function ClaimPage() {
  const { id } = useParams();
  const { user } = useUser();
  const nav = useNavigate();
  const patient = user.role === "patient";
  const [c, setC] = useState(null);
  const [record, setRecord] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const file = useRef(null);
  const load = () => api.get(`/api/claims/${id}`).then(setC).catch((e) => setErr(e.message));
  useEffect(() => {
    load();
    return liveEvents((e) => { if ((e.type === "claim" && String(e.id) === id) || e.type === "document") load(); });
  }, [id]);
  useEffect(() => {
    if (!c?.can_edit) return;
    api.get(patient ? "/api/patients/me" : `/api/patients/${c.patient_id}`).then(setRecord).catch(() => {});
  }, [c?.patient_id, c?.can_edit]);
  const docLink = (d) => (patient ? `/me/documents/${d}` : `/documents/${d}`);
  const run = async (what, fn) => {
    setBusy(what); setErr("");
    try { setC(await fn()); } catch (e) { setErr(e.message); } finally { setBusy(""); }
  };
  const upload = (files) => {
    if (!files.length) return;
    run("upload", async () => {
      const fd = new FormData();
      for (const f of files) fd.append("files", f);
      const sums = await Promise.all(files.map(sha256Hex));
      if (sums.every(Boolean)) for (const h of sums) fd.append("sha256", h);  // one per file, same order
      return api.post(`/api/claims/${id}/documents`, fd);
    });
  };
  if (err && !c) return <div className="notice crit">{err}</div>;
  if (!c) return <Loading />;
  const r = c.result;
  const docs = c.documents_list;
  const inClaim = new Set(docs.map((d) => d.id));
  const fromRecord = (record?.documents || []).filter((d) => !inClaim.has(d.id) && ["discharge_summary", "lab_report", "prescription", "hospital_bill", "payment_receipt", "claim_form", "policy_schedule"].includes(d.doc_type));
  const missing = REQUIRED.filter((t) => !docs.some((d) => d.doc_type === t));
  const reading = docs.some((d) => ["queued", "ocr_running", "extracting"].includes(d.status));
  const f = findings(r);
  const s = r?.summary || {};

  return (
    <>
      <div className="crumbs"><Link to={patient ? "/me" : "/claims"}>{patient ? "My claims" : "Claims"}</Link> / {c.claim_no}</div>
      <div className="head">
        <div>
          <div className="row" style={{ gap: 10, marginBottom: 10 }}><StatusPill status={c.status} claim />{!patient && <span className="muted">{c.patient_name}</span>}</div>
          <h1 style={{ maxWidth: "15em" }}>{c.title || (patient ? "Your new claim" : `New claim for ${c.patient_name}`)}</h1>
          <p className="lede">{c.status === "incomplete" && c.state_reason ? c.state_reason : SAYS[c.status]}</p>
          {(s.hospital || s.insurer) && <div className="muted small" style={{ marginTop: 8 }}>{[s.hospital, s.admitted && `${fmtDate(s.admitted)} to ${fmtDate(s.discharged)}`, s.insurer, s.policy_no && `policy ${s.policy_no}`].filter(Boolean).join(". ")}</div>}
        </div>
        {r && (
          <div style={{ textAlign: "right" }}>
            <div className="muted">{c.status === "approved" ? "Approved" : "Expected payout"}</div>
            <div className="big-money">{inr(c.status === "approved" ? c.approved_amount : r.admissible.amount)}</div>
            <div className="muted">of {inr(r.admissible.claimed ?? r.admissible.billed)} {r.admissible.claimed != null ? "claimed" : "billed"}</div>
          </div>
        )}
      </div>
      {err && <div className="notice crit" role="alert">{err}</div>}
      {c.decision_note && (c.status === "docs_requested" || c.status === "rejected" || c.status === "approved") && (
        <div className={`notice ${c.status === "approved" ? "ok" : c.status === "rejected" ? "crit" : "warn"}`}><b>{c.reviewer || "The insurer"} wrote:</b> {c.decision_note}</div>
      )}

      <div className="grid-2">
        <div className="stack">
          {c.can_edit && (
            <section className="panel green">
              <div className="spread"><h2>{missing.length ? `${missing.length} ${missing.length === 1 ? "paper" : "papers"} still needed` : "All the required papers are here"}</h2></div>
              <p className="muted" style={{ marginTop: 6 }}>{missing.length ? "Photos are fine, as long as the whole page is in the picture." : "Send the claim and MediScan checks it against the policy in a few seconds."}</p>
              <div className="row" style={{ marginTop: 18 }}>
                <button className="light" disabled={!!busy} onClick={() => file.current.click()}>{busy === "upload" ? "Uploading" : "Add papers"}</button>
                <button className="light" style={{ background: missing.length ? "transparent" : "#fff", color: missing.length ? "#fff" : "var(--green)", borderColor: "#fff" }}
                  disabled={!!busy || docs.length === 0 || reading} onClick={() => run("submit", () => api.post(`/api/claims/${id}/submit`))}
                  title={reading ? "Wait until every paper is read" : ""}>
                  {busy === "submit" ? "Checking" : c.status === "draft" ? "Send for checking" : "Send again"}
                </button>
              </div>
              <input ref={file} type="file" multiple accept="image/*,application/pdf" style={{ display: "none" }} onChange={(e) => { upload([...e.target.files]); e.target.value = ""; }} />
              {reading && <p style={{ marginTop: 12, color: "var(--green-soft)" }} className="small">Reading the new papers. You can send the claim once they're done.</p>}
            </section>
          )}

          {r && f.length > 0 && (
            <section className="panel">
              <h2>{f.some((x) => x.status === "fail") ? "What needs fixing" : "Worth a look"}</h2>
              {f.map((x) => <Finding key={x.id} check={x} docs={docs} snippets={!patient} onOpen={(e) => nav(docLink(e.document_id))} />)}
            </section>
          )}

          {r && (
            <section className="panel">
              <h2>From the bill to the payout</h2>
              <Money result={r} />
            </section>
          )}

          {r && !patient && (
            <section>
              <h2>Everything that checks out</h2>
              <Passed result={r} />
            </section>
          )}
        </div>

        <aside className="stack">
          <section className="panel">
            <h2>Papers in this claim</h2>
            <div className="ruled">
              {docs.map((d) => (
                <div key={d.id}>
                  <Link to={docLink(d.id)} style={{ textDecoration: "none", minWidth: 0 }}><b>{DOC_TITLES[d.doc_type]}</b>
                    <span className="muted tiny" style={{ display: "block", overflow: "hidden", textOverflow: "ellipsis" }}>{d.filename}</span></Link>
                  <span className="row" style={{ gap: 10, flexWrap: "nowrap" }}>
                    {["queued", "ocr_running", "extracting", "failed"].includes(d.status) && <StatusPill status={d.status} />}
                    {c.can_edit && <button className="link small" onClick={() => run("detach", () => api.del(`/api/claims/${id}/documents/${d.id}`))}>Remove</button>}
                  </span>
                </div>
              ))}
              {docs.length === 0 && <div className="muted">None yet.</div>}
            </div>
            {c.can_edit && fromRecord.length > 0 && (
              <div style={{ marginTop: 20 }}>
                <h3>Already in {patient ? "your" : "the patient's"} record</h3>
                <div className="ruled">
                  {fromRecord.slice(0, 6).map((d) => (
                    <div key={d.id}><span><b>{DOC_TITLES[d.doc_type]}</b><span className="muted tiny" style={{ display: "block" }}>{d.document_date ? fmtDate(d.document_date) : d.filename}</span></span>
                      <button className="small" disabled={!!busy} onClick={() => run("attach", () => api.post(`/api/claims/${id}/attach-existing`, [d.id]))}>Add</button></div>
                  ))}
                </div>
              </div>
            )}
          </section>
          <section className="panel tint">
            <h2>What the insurer needs</h2>
            <Checklist docs={docs} />
          </section>
          <section>
            <h2>History</h2>
            <History events={c.events} />
          </section>
        </aside>
      </div>
    </>
  );
}
