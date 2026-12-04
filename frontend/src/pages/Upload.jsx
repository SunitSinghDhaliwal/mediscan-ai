import React, { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, DOC_TITLES, liveEvents, sha256Hex } from "../api.js";
import { StatusPill } from "../components/bits.jsx";

export default function Upload() {
  const [params] = useSearchParams();
  const [patients, setPatients] = useState([]);
  const [patientId, setPatientId] = useState(params.get("patient") || "");
  const [items, setItems] = useState([]);
  const [over, setOver] = useState(false);
  const input = useRef(null);

  useEffect(() => { api.get("/api/patients?limit=200").then(setPatients).catch(() => {}); }, []);
  useEffect(() => liveEvents((e) => {
    if (e.type !== "document") return;
    setItems((xs) => xs.map((x) => (x.id === e.id ? { ...x, status: e.status, doc_type: e.doc_type ?? x.doc_type, confidence: e.confidence ?? x.confidence } : x)));
  }), []);
  // the socket can miss an event; poll anything still being read
  useEffect(() => {
    const pending = items.filter((x) => x.id && ["queued", "ocr_running", "extracting"].includes(x.status));
    if (!pending.length) return undefined;
    const t = setTimeout(() => Promise.all(pending.map((x) => api.get(`/api/documents/${x.id}`).catch(() => null))).then((ds) => {
      setItems((xs) => xs.map((x) => { const d = ds.find((y) => y && y.id === x.id); return d ? { ...x, status: d.status, doc_type: d.doc_type, confidence: d.confidence, low: d.low_conf_fields } : x; }));
    }), 2500);
    return () => clearTimeout(t);
  }, [items]);

  const send = async (files) => {
    for (const f of files) {
      const key = `${f.name}-${Date.now()}-${Math.random()}`;
      setItems((xs) => [{ key, name: f.name, status: "uploading" }, ...xs]);
      const fd = new FormData();
      fd.append("file", f);
      if (patientId) fd.append("patient_id", patientId);
      const sum = await sha256Hex(f);
      if (sum) fd.append("sha256", sum);
      try {
        const d = await api.post("/api/documents", fd);
        setItems((xs) => xs.map((x) => (x.key === key ? { ...x, id: d.id, status: d.status } : x)));
      } catch (e) {
        const dup = e.status === 409;
        setItems((xs) => xs.map((x) => (x.key === key ? { ...x, status: "failed", error: dup ? "Already uploaded earlier" : e.message } : x)));
      }
    }
  };
  return (
    <>
      <div className="head">
        <div>
          <h1>Upload papers</h1>
          <p className="lede">Encounter forms, prescriptions, lab reports, discharge summaries, bills and claim forms. MediScan works out what each paper is and who it belongs to.</p>
        </div>
      </div>
      <div className="grid-2">
        <div className={"drop" + (over ? " over" : "")} role="button" tabIndex={0} aria-label="Choose files to upload"
          onClick={() => input.current.click()} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current.click()}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); send([...e.dataTransfer.files]); }}>
          <div style={{ display: "flex", justifyContent: "center", gap: 0, marginBottom: 22 }} aria-hidden="true">
            <span className="thumb" style={{ width: 70, height: 90, transform: "rotate(-8deg) translateX(14px)" }} />
            <span className="thumb" style={{ width: 70, height: 90, transform: "rotate(2deg)", zIndex: 1 }} />
            <span className="thumb" style={{ width: 70, height: 90, transform: "rotate(10deg) translateX(-14px)" }} />
          </div>
          <h2>Drop scans or photos here</h2>
          <p className="muted" style={{ marginTop: 8 }}>or <span className="ul" style={{ color: "var(--text)", fontWeight: 600 }}>choose files</span>. JPG, PNG, TIFF or PDF, up to 25 MB each. Stored encrypted.</p>
          <input ref={input} type="file" multiple accept="image/*,application/pdf" style={{ display: "none" }} onChange={(e) => { send([...e.target.files]); e.target.value = ""; }} />
        </div>
        <section className="panel tint">
          <label className="field">Whose papers are these?
            <select value={patientId} onChange={(e) => setPatientId(e.target.value)}>
              <option value="">Work it out from the name on each paper</option>
              {patients.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
            </select>
          </label>
          <p className="muted small" style={{ marginTop: 12 }}>MediScan matches by name and date of birth. Anything it can't match waits in Papers to check for you to pick the patient.</p>
        </section>
      </div>
      {items.length > 0 && (
        <section>
          <h2>Uploaded just now</h2>
          <div className="ruled">
            {items.map((x) => (
              <div key={x.key}>
                <span style={{ minWidth: 0 }}><b>{x.doc_type ? DOC_TITLES[x.doc_type] : x.name}</b>
                  <span className="muted small" style={{ display: "block" }}>{x.doc_type ? x.name : x.status === "uploading" ? "Uploading" : ""}</span>
                  {x.error && <span className="error" style={{ display: "block" }}>{x.error}</span>}</span>
                <span className="row" style={{ gap: 12, flexWrap: "nowrap" }}>
                  {x.status === "uploading" ? <span className="pill info">Uploading</span> : <StatusPill status={x.status} />}
                  {x.id && x.status === "needs_review" && <Link className="btn small primary" to={`/documents/${x.id}`}>Check it</Link>}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
