import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ago, api, DOC_TITLES, liveEvents, pct } from "../api.js";
import { Loading, StatusPill } from "../components/bits.jsx";

const CLINICAL = new Set(["intake", "prescription", "lab_report", "discharge_summary", "patient_encounter_form", "encounter_form_child", "unknown"]);

export default function ReviewQueue() {
  const nav = useNavigate();
  const [docs, setDocs] = useState(null);
  const [patients, setPatients] = useState({});
  const [tab, setTab] = useState("clinical");
  const load = () => {
    api.get("/api/documents?limit=500").then(setDocs);
    api.get("/api/patients?limit=200").then((ps) => setPatients(Object.fromEntries(ps.map((p) => [p.id, p]))));
  };
  useEffect(() => { load(); return liveEvents(() => load()); }, []);
  if (!docs) return <Loading />;
  const busy = docs.filter((d) => ["queued", "ocr_running", "extracting"].includes(d.status));
  const waiting = docs.filter((d) => d.status === "needs_review" || d.status === "failed")
    .filter((d) => (tab === "clinical" ? CLINICAL.has(d.doc_type) : !CLINICAL.has(d.doc_type)))
    .sort((a, b) => (b.low_conf_fields || 0) - (a.low_conf_fields || 0));
  return (
    <>
      <div className="topbar" style={{ paddingRight: 60 }}>
        <div>
          <h1>Review queue</h1>
          <div className="muted small" style={{ marginTop: 4 }}>Extracted documents waiting for a clinician. Nothing reaches a patient record until it's approved here.</div>
        </div>
      </div>
      {busy.length > 0 && <div className="notice warn">{busy.length} document(s) being read right now...</div>}
      <section className="card flush">
        <div className="card-head">
          <div className="chips">
            <button className={"chip" + (tab === "clinical" ? " on" : "")} onClick={() => setTab("clinical")}>Clinical documents</button>
            <button className={"chip" + (tab === "insurance" ? " on" : "")} onClick={() => setTab("insurance")}>Insurance documents</button>
          </div>
          <span className="muted small">{waiting.length} waiting</span>
        </div>
        <div className="table-wrap">
          <table className="list" style={{ minWidth: 720 }}>
            <thead><tr><th>Document</th><th>Patient</th><th>Engine</th><th>Confidence</th><th>To check</th><th>Status</th><th>Uploaded</th></tr></thead>
            <tbody>
              {waiting.map((d) => (
                <tr key={d.id} className="click" onClick={() => nav(`/documents/${d.id}`)}>
                  <td><span style={{ fontWeight: 500, color: "var(--accent)" }}>{DOC_TITLES[d.doc_type]}</span><div className="tiny muted">{d.filename}</div></td>
                  <td>{d.patient_id ? patients[d.patient_id]?.full_name || `#${d.patient_id}` : <span className="pill warn">Not linked</span>}</td>
                  <td className="small muted">{d.ocr_engine || "-"}</td>
                  <td>{pct(d.confidence)}</td>
                  <td>{d.low_conf_fields ? <span className="pill warn">{d.low_conf_fields} field{d.low_conf_fields > 1 ? "s" : ""}</span> : <span className="pill ok">none</span>}</td>
                  <td><StatusPill status={d.status} /></td>
                  <td className="muted small">{ago(d.created_at)}</td>
                </tr>
              ))}
              {waiting.length === 0 && <tr><td colSpan={7} className="muted">Nothing waiting. New uploads appear here as soon as they're read.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
