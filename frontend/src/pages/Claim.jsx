import React, { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, DOC_TITLES, inr, liveEvents } from "../api.js";
import { useUser } from "../App.jsx";
import { Loading, StatusPill } from "../components/bits.jsx";
import { Admissible, Checklist, Checks, ScoreCard, Timeline } from "../components/claimbits.jsx";

const MSG = {
  draft: ["info", "Attach your hospital papers, then submit. Each document is read automatically."],
  incomplete: ["warn", null],
  under_review: ["ok", "Checked and sent to the insurer's reviewer."],
  docs_requested: ["warn", "The reviewer asked for more documents."],
  approved: ["ok", null],
  rejected: ["crit", null],
};

export default function ClaimPage() {
  const { id } = useParams();
  const { user } = useUser();
  const nav = useNavigate();
  const [c, setC] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const input = useRef(null);
  const load = () => api.get(`/api/claims/${id}`).then(setC).catch((e) => setErr(e.message));
  useEffect(() => {
    load();
    const t = setInterval(load, 5000);  // documents finish in the background
    const off = liveEvents((e) => (e.type === "claim" && String(e.id) === id) || e.type === "document" ? load() : null);
    return () => { clearInterval(t); off(); };
  }, [id]);
  const upload = async (files) => {
    if (!files.length) return;
    setBusy(true); setErr("");
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    try { setC(await api.post(`/api/claims/${id}/documents`, fd)); } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const submit = async () => {
    setBusy(true); setErr("");
    try { setC(await api.post(`/api/claims/${id}/submit`)); } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const detach = async (docId) => {
    try { setC(await api.del(`/api/claims/${id}/documents/${docId}`)); } catch (e) { setErr(e.message); }
  };
  if (err && !c) return <div className="error">{err}</div>;
  if (!c) return <Loading />;
  const r = c.result;
  const [tone, text] = MSG[c.status];
  const processing = c.documents_list.some((d) => ["queued", "ocr_running", "extracting"].includes(d.status));
  const patient = user.role === "patient";
  const docLink = (d) => (patient ? `/me/documents/${d}` : `/documents/${d}`);
  return (
    <>
      <div className="small muted"><a href="/claims" onClick={(e) => { e.preventDefault(); nav("/claims"); }}>Claims</a> / {c.claim_no}</div>
      <div className="topbar" style={{ paddingRight: 60 }}>
        <div>
          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
            <h1>{c.claim_no}</h1><StatusPill status={c.status} />
          </div>
          <div className="muted small" style={{ marginTop: 4 }}>{[c.patient_name, c.title, r?.summary?.insurer, r?.summary?.policy_no && `Policy ${r.summary.policy_no}`].filter(Boolean).join(" · ")}</div>
        </div>
        {c.can_edit && (
          <button className="primary" onClick={submit} disabled={busy || processing || !c.documents_list.length}
            title={processing ? "Wait until all documents are read" : ""}>
            {c.status === "draft" ? "Submit claim" : "Re-submit with new documents"}
          </button>
        )}
      </div>
      <div className={`notice ${tone === "info" ? "ok" : tone}`}>
        {c.status === "incomplete" ? `Missing: ${r?.summary?.documents_missing?.join(", ")}. Upload it and submit again.` :
          c.status === "approved" ? `Approved${c.approved_amount != null ? ` - ${inr(c.approved_amount)}` : ""}. ${c.decision_note || ""}` :
          c.status === "rejected" ? `Rejected. ${c.decision_note || ""}` :
          c.status === "docs_requested" ? `${text} ${c.decision_note || ""}` : text}
      </div>
      {err && <div className="error" role="alert">{err}</div>}
      {r && <ScoreCard claim={c} />}
      <div className="row">
        <div className="grow">
          {c.can_edit && (
            <div className={"drop" + (over ? " over" : "")} role="button" tabIndex={0}
              onClick={() => input.current.click()} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current.click()}
              onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
              onDrop={(e) => { e.preventDefault(); setOver(false); upload([...e.dataTransfer.files]); }}>
              <div style={{ fontWeight: 500 }}>{busy ? "Uploading..." : "Add documents: drop photos or scans here, or click to choose"}</div>
              <div className="small muted" style={{ marginTop: 4 }}>Claim form, policy e-card, discharge summary, final bill, payment receipt, lab reports, prescriptions</div>
              <input ref={input} type="file" multiple accept="image/*,application/pdf" style={{ display: "none" }} onChange={(e) => upload([...e.target.files])} />
            </div>
          )}
          <section className="card">
            <h2 style={{ marginBottom: 10 }}>Documents ({c.documents_list.length})</h2>
            {c.documents_list.map((d) => (
              <div key={d.id} style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center", padding: "8px 0", borderTop: "1px solid var(--line-soft)" }}>
                <div style={{ flex: "1 1 220px" }}>
                  <a href={docLink(d.id)} onClick={(e) => { e.preventDefault(); nav(docLink(d.id)); }} style={{ fontWeight: 500 }}>{DOC_TITLES[d.doc_type]}</a>
                  <span className="tiny muted"> · {d.filename}</span>
                </div>
                {["queued", "ocr_running", "extracting"].includes(d.status) ? <span className="pill accent">Reading...</span>
                  : <span className="small muted">{d.confidence != null ? `${Math.round(d.confidence * 100)}% confidence` : ""}</span>}
                {c.can_edit && <button className="small" onClick={() => detach(d.id)} aria-label={`Remove ${d.filename}`}>Remove</button>}
              </div>
            ))}
            {c.documents_list.length === 0 && <div className="muted small">No documents yet.</div>}
          </section>
          {r && (
            <section className="card">
              <h2 style={{ marginBottom: 10 }}>What we checked</h2>
              <Checks result={r} compact={patient} onEvidence={(e) => nav(docLink(e.document_id))} />
            </section>
          )}
        </div>
        <aside className="side">
          <section className="card"><h2 style={{ marginBottom: 8 }}>Checklist</h2><Checklist docs={c.documents_list} /></section>
          {r && <section className="card"><h2 style={{ marginBottom: 10 }}>Amount</h2><Admissible result={r} /></section>}
          <section className="card"><h2 style={{ marginBottom: 10 }}>Progress</h2><Timeline events={c.events} /></section>
        </aside>
      </div>
    </>
  );
}
