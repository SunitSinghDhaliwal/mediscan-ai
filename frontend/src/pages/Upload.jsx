import React, { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, DOC_TITLES, liveEvents, pct } from "../api.js";
import { StatusPill } from "../components/bits.jsx";

export default function Upload() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [patients, setPatients] = useState([]);
  const [patientId, setPatientId] = useState(params.get("patient") || "");
  const [items, setItems] = useState([]); // {name, id?, status, error?, doc?}
  const [over, setOver] = useState(false);
  const input = useRef(null);

  useEffect(() => { api.get("/api/patients?limit=200").then(setPatients); }, []);
  useEffect(() => liveEvents((e) => {
    if (e.type !== "document") return;
    setItems((xs) => xs.map((x) => (x.id === e.id ? { ...x, status: e.status, doc_type: e.doc_type, confidence: e.confidence, patient_id: e.patient_id } : x)));
  }), []);

  const send = async (files) => {
    for (const f of files) {
      const row = { name: f.name, status: "uploading" };
      setItems((xs) => [row, ...xs]);
      const fd = new FormData();
      fd.append("file", f);
      if (patientId) fd.append("patient_id", patientId);
      try {
        const d = await api.post("/api/documents", fd);
        setItems((xs) => xs.map((x) => (x === row ? { ...x, id: d.id, status: d.status } : x)));
      } catch (e) {
        const dup = e.status === 409;
        setItems((xs) => xs.map((x) => (x === row ? { ...x, status: "failed", error: dup ? "Already uploaded" : e.message } : x)));
      }
    }
  };
  return (
    <>
      <div className="topbar" style={{ paddingRight: 60 }}>
        <div>
          <h1>Upload documents</h1>
          <div className="muted small" style={{ marginTop: 4 }}>Scans or PDFs: encounter forms, prescriptions, lab reports, discharge summaries, bills, claim forms. Type is detected automatically.</div>
        </div>
      </div>
      <div className="card" style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
        <label className="field" style={{ flex: "1 1 300px" }}>Patient (optional - leave empty to match automatically)
          <select value={patientId} onChange={(e) => setPatientId(e.target.value)}>
            <option value="">Match automatically from the document</option>
            {patients.map((p) => <option key={p.id} value={p.id}>{p.full_name} · {p.mrn}</option>)}
          </select>
        </label>
      </div>
      <div className={"drop" + (over ? " over" : "")} role="button" tabIndex={0}
        onClick={() => input.current.click()} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current.click()}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); send([...e.dataTransfer.files]); }}>
        <div style={{ fontSize: 17, fontWeight: 500 }}>Drop scans here or click to choose</div>
        <div className="muted small" style={{ marginTop: 6 }}>JPG, PNG, TIFF, WEBP or PDF · up to 25 MB each · stored encrypted</div>
        <input ref={input} type="file" multiple accept="image/*,application/pdf" style={{ display: "none" }} onChange={(e) => send([...e.target.files])} />
      </div>
      {items.length > 0 && (
        <section className="card flush">
          <div className="card-head"><h2>This session</h2></div>
          <table className="list">
            <thead><tr><th>File</th><th>Detected as</th><th>Status</th><th>Confidence</th><th></th></tr></thead>
            <tbody>
              {items.map((x, i) => (
                <tr key={i}>
                  <td>{x.name}{x.error && <div className="error">{x.error}</div>}</td>
                  <td>{x.doc_type ? DOC_TITLES[x.doc_type] : "-"}</td>
                  <td>{x.status === "uploading" ? <span className="pill info">Uploading</span> : <StatusPill status={x.status} />}</td>
                  <td>{pct(x.confidence)}</td>
                  <td>{x.id && x.status === "needs_review" && <button className="small primary" onClick={() => nav(`/documents/${x.id}`)}>Review</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}
