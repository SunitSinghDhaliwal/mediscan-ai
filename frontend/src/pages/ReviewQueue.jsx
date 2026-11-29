import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ago, api, DOC_TITLES, liveEvents } from "../api.js";
import { engineName, Loading } from "../components/bits.jsx";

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
  const all = docs.filter((d) => d.status === "needs_review" || d.status === "failed");
  const waiting = all.filter((d) => (tab === "clinical" ? CLINICAL.has(d.doc_type) : !CLINICAL.has(d.doc_type)))
    .sort((a, b) => (!a.patient_id - !b.patient_id) || (b.low_conf_fields || 0) - (a.low_conf_fields || 0));
  const nClin = all.filter((d) => CLINICAL.has(d.doc_type)).length;
  return (
    <>
      <div className="head">
        <div>
          <h1>Papers to check</h1>
          <p className="lede">Nothing reaches a patient record until someone signs it off here. Papers with values to check are at the top.</p>
        </div>
        <Link className="btn primary" to="/upload">Upload papers</Link>
      </div>
      {busy.length > 0 && <div className="notice info">Reading {busy.length} {busy.length === 1 ? "paper" : "papers"} right now. They'll appear here when done.</div>}
      <div className="seg" role="tablist" style={{ alignSelf: "flex-start" }}>
        <button role="tab" aria-selected={tab === "clinical"} className={tab === "clinical" ? "on" : ""} onClick={() => setTab("clinical")}>Clinical papers ({nClin})</button>
        <button role="tab" aria-selected={tab === "insurance"} className={tab === "insurance" ? "on" : ""} onClick={() => setTab("insurance")}>Insurance papers ({all.length - nClin})</button>
      </div>
      <div className="table-wrap">
        <table className="list" style={{ minWidth: 760 }}>
          <thead><tr><th>Paper</th><th>Patient</th><th>To check</th><th>Read by</th><th>Uploaded</th></tr></thead>
          <tbody>
            {waiting.map((d) => (
              <tr key={d.id} className="click" onClick={() => nav(`/documents/${d.id}`)}>
                <td>
                  <div className="row" style={{ gap: 12, flexWrap: "nowrap" }}>
                    <span className="thumb" style={{ width: 30, height: 38, flex: "0 0 30px" }} />
                    <div><Link to={`/documents/${d.id}`} onClick={(e) => e.stopPropagation()} style={{ fontWeight: 700, textDecoration: "none" }}>{DOC_TITLES[d.doc_type]}</Link>
                      <div className="tiny muted">{d.filename}</div></div>
                  </div>
                </td>
                <td>{d.patient_id ? patients[d.patient_id]?.full_name || "Patient" : <span className="pill warn">Not matched</span>}</td>
                <td>{d.status === "failed" ? <span className="pill crit">Couldn't read</span>
                  : d.low_conf_fields ? <span style={{ color: "var(--amber)", fontWeight: 600 }}>{d.low_conf_fields} {d.low_conf_fields === 1 ? "value" : "values"}</span>
                  : <span style={{ color: "var(--ok)", fontWeight: 600 }}>Read cleanly</span>}</td>
                <td className="muted small">{engineName(d.ocr_engine)}</td>
                <td className="muted small">{ago(d.created_at)}</td>
              </tr>
            ))}
            {waiting.length === 0 && <tr><td colSpan={5} className="muted" style={{ padding: "28px 0" }}>Nothing waiting. New uploads appear here as soon as they're read.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}
