import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, DOC_TITLES, fmtDate, inr, liveEvents } from "../api.js";
import { DocImage, Loading, scoreColor, StatusPill } from "../components/bits.jsx";
import { Admissible, Checks, ScoreCard, Timeline } from "../components/claimbits.jsx";

function Queue({ claims, current }) {
  const nav = useNavigate();
  const waiting = claims.filter((c) => c.status === "under_review").sort((a, b) => (b.flagged - a.flagged) || (a.score - b.score));
  const other = claims.filter((c) => c.status !== "under_review");
  const Item = ({ c }) => (
    <a href={`/review/claims/${c.id}`} onClick={(e) => { e.preventDefault(); nav(`/review/claims/${c.id}`); }}
      style={{ display: "block", padding: 10, borderRadius: 8, background: String(c.id) === current ? "var(--accent-soft)" : "transparent",
        border: String(c.id) === current ? "1px solid var(--accent-line)" : "1px solid transparent" }}>
      <div style={{ display: "flex", justifyContent: "space-between", color: "var(--text)", fontWeight: 500, fontSize: 14 }}>
        <span className="mono">{c.claim_no}</span>
        {c.status === "under_review" ? <span style={{ color: scoreColor(c.score) }}>{c.score}</span> : <StatusPill status={c.status} />}
      </div>
      <div className="tiny muted">{c.patient_name} · {(c.title || "").split(",")[0]} · {inr(c.claimed_amount)}</div>
      {c.flagged && c.status === "under_review" && <div className="tiny" style={{ color: "var(--crit)" }}>Flagged: {c.state_reason}</div>}
    </a>
  );
  return (
    <nav aria-label="Claims queue" className="card" style={{ flex: "1 1 260px", maxWidth: 320, padding: 10, display: "flex", flexDirection: "column", gap: 4 }}>
      <div className="tiny muted" style={{ padding: "4px 8px", textTransform: "uppercase", letterSpacing: ".05em" }}>Waiting for decision ({waiting.length})</div>
      {waiting.map((c) => <Item key={c.id} c={c} />)}
      {waiting.length === 0 && <div className="small muted" style={{ padding: 8 }}>Queue is empty.</div>}
      <div className="tiny muted" style={{ padding: "14px 8px 4px", textTransform: "uppercase", letterSpacing: ".05em" }}>Other claims</div>
      {other.map((c) => <Item key={c.id} c={c} />)}
    </nav>
  );
}

export default function ReviewerClaim() {
  const { id } = useParams();
  const nav = useNavigate();
  const [claims, setClaims] = useState(null);
  const [c, setC] = useState(null);
  const [docSel, setDocSel] = useState(null);
  const [focus, setFocus] = useState(null);
  const [doc, setDoc] = useState(null);
  const [note, setNote] = useState("");
  const [amount, setAmount] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const loadList = () => api.get("/api/claims").then(setClaims);
  useEffect(() => { loadList(); return liveEvents((e) => e.type === "claim" && loadList()); }, []);
  useEffect(() => {
    if (!id && claims) {
      const first = claims.filter((x) => x.status === "under_review").sort((a, b) => (b.flagged - a.flagged) || (a.score - b.score))[0];
      if (first) nav(`/review/claims/${first.id}`, { replace: true });
    }
  }, [id, claims]);
  useEffect(() => {
    if (!id) return;
    setC(null); setDoc(null); setFocus(null); setNote(""); setErr("");
    api.get(`/api/claims/${id}`).then((x) => {
      setC(x);
      setAmount(x.admissible_amount != null ? String(Math.round(x.admissible_amount)) : "");
      const firstEv = x.result?.checks.find((ch) => ch.status !== "pass" && ch.evidence?.some((e) => e.document_id));
      const d = firstEv ? firstEv.evidence.find((e) => e.document_id) : null;
      setDocSel(d ? d.document_id : x.documents_list[0]?.id);
      if (d) setFocus(d);
    }).catch((e) => setErr(e.message));
  }, [id]);
  useEffect(() => { if (docSel) api.get(`/api/documents/${docSel}`).then(setDoc); }, [docSel]);

  const showEvidence = (e) => { setDocSel(e.document_id); setFocus(e); };
  const decide = async (decision) => {
    setBusy(true); setErr("");
    try {
      const body = { decision, note };
      if (decision === "approve" && amount !== "") body.approved_amount = Number(amount);
      setC(await api.post(`/api/claims/${id}/decision`, body));
      loadList();
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  if (!claims) return <Loading />;
  const ext = doc?.extraction;
  const boxes = [];
  if (ext && focus && String(doc.id) === String(focus.document_id)) {
    if (focus.box) boxes.push({ key: "focus", label: focus.label || focus.field, value: focus.value, box: focus.box, cls: "bad" });
    else if (focus.field && ext.fields?.[focus.field]?.box) boxes.push({ key: "focus", label: focus.field, value: "", box: ext.fields[focus.field].box, cls: "bad" });
  }
  const r = c?.result;
  return (
    <>
      <div className="topbar" style={{ paddingRight: 60 }}>
        <div>
          <h1>Claims review</h1>
          <div className="muted small" style={{ marginTop: 4 }}>Validated and scored by MediScan; you make the decision. Flagged claims need a written reason.</div>
        </div>
      </div>
      <div className="row">
        <Queue claims={claims} current={id} />
        {!id && <div className="muted">Select a claim.</div>}
        {id && !c && <div className="grow"><Loading /></div>}
        {c && (
          <div className="grow">
            <div>
              <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                <h2 style={{ fontSize: 21 }} className="mono">{c.claim_no}</h2>
                <StatusPill status={c.status} />
                {c.flagged && c.status === "under_review" && <span className="pill crit">Manual review · {c.state_reason}</span>}
              </div>
              <div className="muted small" style={{ marginTop: 4 }}>
                {[c.patient_name, r?.summary?.insurer, r?.summary?.policy_no && `Policy ${r.summary.policy_no}`, r?.summary?.hospital,
                  r?.summary?.admitted && `${fmtDate(r.summary.admitted)} - ${fmtDate(r.summary.discharged)}`, r?.summary?.diagnosis].filter(Boolean).join(" · ")}
              </div>
            </div>
            <ScoreCard claim={c} />
            <div className="row">
              <section className="card" style={{ flex: "1 1 400px", minWidth: 0 }} aria-label="Checks">
                <h2 style={{ marginBottom: 10 }}>Checks</h2>
                <Checks result={r} onEvidence={showEvidence} />
              </section>
              <div style={{ flex: "1 1 360px", minWidth: 0, display: "flex", flexDirection: "column", gap: 16 }}>
                <section className="card" aria-label="Admissible amount"><h2 style={{ marginBottom: 10 }}>Estimated admissible amount</h2><Admissible result={r} /></section>
                {c.can_decide && (
                  <section className="card" aria-label="Decision">
                    <h2 style={{ marginBottom: 8 }}>Decision</h2>
                    <label className="field">Reason {c.flagged ? "(required - this claim is flagged)" : "(required to reject or request documents)"}
                      <textarea rows={3} value={note} onChange={(e) => { setNote(e.target.value); setErr(""); }} placeholder="Diagnosis on the claim form doesn't match the discharge summary." />
                    </label>
                    <label className="field" style={{ marginTop: 8 }}>Amount to approve (Rs.)
                      <input type="number" min="0" step="1" value={amount} onChange={(e) => setAmount(e.target.value)} />
                    </label>
                    {err && <div className="error" role="alert" style={{ marginTop: 6 }}>{err}</div>}
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 10 }}>
                      <button style={{ flex: 1 }} disabled={busy} onClick={() => decide("request_docs")}>Request documents</button>
                      <button style={{ flex: 1 }} className="danger" disabled={busy} onClick={() => decide("reject")}>Reject</button>
                      <button style={{ flex: 1 }} className="primary" disabled={busy || c.result?.checks.some((x) => x.hard && x.status === "fail")}
                        title={c.result?.checks.some((x) => x.hard && x.status === "fail") ? "A blocking check failed" : ""}
                        onClick={() => decide("approve")}>Approve {amount ? inr(Number(amount)) : ""}</button>
                    </div>
                  </section>
                )}
                {!c.can_decide && c.decision_note && <div className="notice ok">Decision by {c.reviewer}: {c.decision_note}</div>}
              </div>
            </div>
            <section className="card" aria-label="Documents">
              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
                <h2>Documents ({c.documents_list.length})</h2>
                <div className="chips">
                  {c.documents_list.map((d) => (
                    <button key={d.id} className={"chip" + (d.id === docSel ? " on" : "")} onClick={() => { setDocSel(d.id); setFocus(null); }}>{DOC_TITLES[d.doc_type]}</button>
                  ))}
                </div>
              </div>
              {focus && <div className="small" style={{ marginBottom: 8 }}>Highlighted: <b>{focus.label || focus.field}</b>{focus.value != null ? ` = ${focus.value}` : ""}</div>}
              {docSel && ext && <DocImage docId={docSel} width={ext.width} height={ext.height} boxes={boxes} focus={boxes.length ? "focus" : null} />}
            </section>
            <section className="card"><h2 style={{ marginBottom: 10 }}>History</h2><Timeline events={c.events} /></section>
          </div>
        )}
      </div>
    </>
  );
}
