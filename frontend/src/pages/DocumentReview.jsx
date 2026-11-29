import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, DOC_TITLES, fmtDate, liveEvents, pct } from "../api.js";
import { useUser } from "../App.jsx";
import { DocImage, Loading, StatusPill } from "../components/bits.jsx";

const fmtVal = (v) => (Array.isArray(v) ? v.join(", ") : v == null ? "" : typeof v === "number" ? v.toLocaleString("en-IN") : String(v));
const HIDE = new Set(["registration"]);

function TableBlock({ name, rows }) {
  if (!rows?.length || HIDE.has(name)) return null;
  const cols = Object.keys(rows[0]).filter((k) => !["box", "conf", "maths_ok", "panel", "value_num", "brand", "head", "sno", "unsupported"].includes(k));
  return (
    <div style={{ padding: "10px 16px" }}>
      <div className="small muted" style={{ marginBottom: 6, textTransform: "capitalize" }}>{name.replace("_", " ")} ({rows.length})</div>
      <div className="table-wrap">
        <table className="list" style={{ fontSize: 13 }}>
          <thead><tr>{cols.map((c) => <th key={c} style={{ padding: "6px 8px" }}>{c.replace("_", " ")}</th>)}</tr></thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>{cols.map((c) => (
                <td key={c} style={{ padding: "6px 8px", color: c === "flag" && r[c] && r[c] !== "N" ? "var(--crit)" : undefined }}>{fmtVal(r[c])}</td>
              ))}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function DocumentReview({ readOnly }) {
  const { id } = useParams();
  const { user } = useUser();
  const nav = useNavigate();
  const [doc, setDoc] = useState(null);
  const [err, setErr] = useState("");
  const [sel, setSel] = useState(null);
  const [edit, setEdit] = useState({});
  const [patients, setPatients] = useState([]);
  const [busy, setBusy] = useState(false);
  const [msg, alertMsg] = useState("");
  const canEdit = !readOnly && (user.role === "clinician" || user.role === "admin");

  const load = () => api.get(`/api/documents/${id}`).then(setDoc).catch((e) => setErr(e.message));
  useEffect(() => {
    load();
    if (canEdit) api.get("/api/patients").then(setPatients);
    return liveEvents((e) => { if (String(e.id) === id && e.type === "document") load(); });
  }, [id]);

  const fieldsByKey = useMemo(() => Object.fromEntries((doc?.fields || []).map((f) => [f.key, f])), [doc]);
  if (err) return <div className="error">{err}</div>;
  if (!doc) return <Loading />;
  const ext = doc.extraction || {};
  const processing = ["queued", "ocr_running", "extracting"].includes(doc.status);
  const ordered = Object.entries(ext.fields || {}).filter(([k, f]) => fieldsByKey[k] && !/\.\d+$/.test(k) || (k.startsWith("vitals.") && fieldsByKey[k]));
  const fieldRows = ordered.filter(([k]) => !k.startsWith("vitals.") && !(/\.\d+$/.test(k)) && !k.startsWith("iv."));
  const vitals = ordered.filter(([k]) => k.startsWith("vitals."));
  const boxes = [];
  for (const [k, f] of Object.entries(ext.fields || {})) {
    const row = fieldsByKey[k];
    if (f.options) {
      for (const o of f.options) if (o.checked) boxes.push({ key: `${k}:${o.option}`, label: k, value: o.option, box: o.box, cls: "tick" });
    } else if (f.box && row) {
      boxes.push({ key: k, label: f.label || k, value: fmtVal(row.value), box: f.box, cls: row.status === "corrected" || row.status === "accepted" ? "" : f.conf < 0.5 ? "bad" : f.conf < 0.8 ? "low" : "" });
    }
  }
  const low = (doc.fields || []).filter((f) => f.confidence < 0.8 && f.status === "pending").length;

  const review = async (f, status, value) => {
    setBusy(true);
    try {
      await api.patch(`/api/documents/${id}/fields/${f.id}`, { status, value });
      setEdit((e) => { const n = { ...e }; delete n[f.key]; return n; });
      await load();
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const act = async (path, body) => {
    setBusy(true);
    try { await api.post(path, body); await load(); } catch (e) { alertMsg(e.message); } finally { setBusy(false); }
  };
  const linkPatient = async (pid) => {
    try { await api.patch(`/api/documents/${id}`, { patient_id: pid ? Number(pid) : null }); load(); } catch (e) { alertMsg(e.message); }
  };
  const createPatient = async () => {
    try {
      const pre = await api.get(`/api/documents/${id}/patient-prefill`);
      if (!pre.full_name) return alertMsg("No name on this document - add the patient by hand.");
      const p = await api.post("/api/patients", { full_name: pre.full_name, dob: pre.dob, sex: pre.sex, phone: pre.phone });
      await linkPatient(p.id);
      setPatients(await api.get("/api/patients"));
    } catch (e) { alertMsg(e.message); }
  };

  return (
    <>
      <div className="topbar" style={{ paddingRight: 60 }}>
        <div>
          <div className="small muted">
            {canEdit ? <a href="/review" onClick={(e) => { e.preventDefault(); nav("/review"); }}>Review queue</a> : <a href="#" onClick={(e) => { e.preventDefault(); nav(-1); }}>Back</a>}
            {doc.patient_id && canEdit && <> / <a href={`/patients/${doc.patient_id}`} onClick={(e) => { e.preventDefault(); nav(`/patients/${doc.patient_id}`); }}>Patient record</a></>}
          </div>
          <h1 style={{ fontSize: 21, marginTop: 2 }}>{DOC_TITLES[doc.doc_type]} <span className="muted small" style={{ fontWeight: 400 }}>· {doc.filename}</span></h1>
        </div>
        <div className="chips" style={{ alignItems: "center" }}>
          <StatusPill status={doc.status} />
          {doc.ocr_engine && <span className="pill accent">{doc.ocr_engine}{doc.ocr_ms ? ` · ${(doc.ocr_ms / 1000).toFixed(1)} s` : ""}</span>}
          {ext.tables?.registration?.[0]?.matched > 0 && <span className="pill info">Layout matched · {ext.tables.registration[0].matched} labels</span>}
          {doc.confidence != null && <span className="pill info">Confidence {pct(doc.confidence)}</span>}
          {low > 0 && <span className="pill warn">{low} field{low > 1 ? "s" : ""} need a look</span>}
        </div>
      </div>
      {processing && <div className="notice warn">Reading this document... the page updates when extraction finishes.</div>}
      {doc.status === "failed" && <div className="notice crit">Extraction failed: {doc.error} {canEdit && <button className="small" onClick={() => act(`/api/documents/${id}/retry`)}>Retry</button>}</div>}
      {msg && <div className="notice crit" role="alert">{msg}</div>}
      <div className="row">
        <section className="card" style={{ flex: "1 1 520px", minWidth: 0, padding: 12 }} aria-label="Scanned page">
          <div className="small muted" style={{ padding: "0 4px 10px", display: "flex", gap: 14, flexWrap: "wrap" }}>
            <span>Boxes show where each value was read:</span>
            <span><span className="dot" style={{ background: "#2BA597" }} />confident</span>
            <span><span className="dot" style={{ background: "#E8A33D" }} />check</span>
            <span><span className="dot" style={{ background: "#B3261E" }} />low</span>
            <span><span className="dot" style={{ background: "#3E6FD8" }} />ticked box</span>
          </div>
          <DocImage docId={id} width={ext.width} height={ext.height} boxes={boxes} focus={sel} onBox={(k) => setSel(k)} />
        </section>
        <section className="card flush" style={{ flex: "1 1 420px", minWidth: 0, maxWidth: 600, display: "flex", flexDirection: "column" }} aria-label="Extracted fields">
          {canEdit && (
            <div style={{ padding: "14px 16px", borderBottom: "1px solid var(--line)" }}>
              <label className="field">Patient
                <div style={{ display: "flex", gap: 8 }}>
                  <select value={doc.patient_id || ""} onChange={(e) => linkPatient(e.target.value)} style={{ flex: 1 }}>
                    <option value="">Not linked{doc.match_note ? ` - ${doc.match_note}` : ""}</option>
                    {patients.map((p) => <option key={p.id} value={p.id}>{p.full_name} · {p.mrn}{p.dob ? ` · ${p.dob}` : ""}</option>)}
                  </select>
                  {!doc.patient_id && <button className="small" onClick={createPatient}>Create patient</button>}
                </div>
              </label>
              {doc.patient_id && doc.match_note && <div className="tiny muted" style={{ marginTop: 4 }}>Auto-linked: {doc.match_note}</div>}
            </div>
          )}
          <div className="fields">
            {fieldRows.map(([k, f]) => {
              const row = fieldsByKey[k];
              const conf = row.status === "accepted" || row.status === "corrected" ? 1 : row.confidence;
              const cls = row.status === "rejected" ? "" : conf < 0.5 ? "bad" : conf < 0.8 ? "low" : "";
              const editing = k in edit;
              return (
                <div key={k} className={`frow ${cls} ${sel === k ? "sel" : ""}`} onClick={() => setSel(k)}>
                  <div className="k">{row.label || f.label || k}</div>
                  <div className="v">
                    {editing ? (
                      <form onSubmit={(e) => { e.preventDefault(); review(row, "corrected", edit[k]); }} style={{ display: "flex", gap: 6 }}>
                        <label htmlFor={`f-${k}`} style={{ position: "absolute", left: -9999 }}>{row.label || k}</label>
                        <input id={`f-${k}`} autoFocus value={edit[k]} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} />
                        <button className="small primary" disabled={busy}>Save</button>
                      </form>
                    ) : (
                      <>
                        <span style={row.status === "rejected" ? { textDecoration: "line-through", color: "var(--muted)" } : null}>{fmtVal(row.value) || <span className="muted">-</span>}</span>
                        {row.status === "corrected" && <span className="tiny muted"> (read "{fmtVal(row.original)}")</span>}
                        {f.corrected && row.status === "pending" && <span className="tiny" style={{ color: "var(--warn)" }}> (read "{fmtVal(f.raw)}", matched dictionary)</span>}
                        {f.valid === false && row.status === "pending" && <span className="tiny" style={{ color: "var(--crit)" }}> · format check failed</span>}
                      </>
                    )}
                  </div>
                  <div className="c">
                    {row.status === "pending" ? <span style={{ color: conf < 0.5 ? "var(--crit)" : conf < 0.8 ? "var(--warn)" : "var(--ok)" }}>{pct(conf)}</span>
                      : <span className="muted">{row.status}</span>}
                    {canEdit && !editing && doc.status !== "approved" && (
                      <div style={{ display: "flex", gap: 4, justifyContent: "flex-end", marginTop: 4 }}>
                        <button className="small" title="Edit" aria-label={`Edit ${row.label || k}`} onClick={(e) => { e.stopPropagation(); setEdit({ ...edit, [k]: fmtVal(row.value) }); }}>Edit</button>
                        {row.status === "pending" && conf < 0.8 && <button className="small" aria-label={`Accept ${row.label || k}`} onClick={(e) => { e.stopPropagation(); review(row, "accepted"); }}>OK</button>}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
            {vitals.length > 0 && (
              <div style={{ padding: "10px 16px" }}>
                <div className="small muted" style={{ marginBottom: 6 }}>Vital signs</div>
                <div style={{ display: "grid", gridTemplateColumns: "90px repeat(3, minmax(0,1fr))", gap: "4px 10px", fontSize: 13 }}>
                  {["time", "temp", "pulse", "bp", "rr", "sao2", "glucose", "gcs"].map((v) => (
                    <React.Fragment key={v}>
                      <span className="muted">{v.toUpperCase()}</span>
                      {[1, 2, 3].map((i) => {
                        const r = fieldsByKey[`vitals.${v}.${i}`];
                        return <span key={i} style={{ color: r && r.confidence < 0.8 && r.status === "pending" ? "var(--warn)" : undefined }}>{r ? fmtVal(r.value) : "-"}</span>;
                      })}
                    </React.Fragment>
                  ))}
                </div>
              </div>
            )}
            {Object.entries(ext.tables || {}).map(([name, rows]) => <TableBlock key={name} name={name} rows={rows} />)}
          </div>
          {canEdit && doc.status !== "approved" && !processing && (
            <div style={{ marginTop: "auto", display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "flex-end", padding: "14px 16px", borderTop: "1px solid var(--line)" }}>
              <button onClick={() => act(`/api/documents/${id}/accept-all`)} disabled={busy}>Accept confident fields</button>
              <button className="primary" disabled={busy || !doc.patient_id} title={doc.patient_id ? "" : "Link a patient first"}
                onClick={() => act(`/api/documents/${id}/approve`).then(() => doc.patient_id && nav(`/patients/${doc.patient_id}`))}>Approve and add to record</button>
            </div>
          )}
          {doc.status === "approved" && <div className="notice ok" style={{ margin: 16 }}>Approved {doc.reviewed_at ? fmtDate(doc.reviewed_at) : ""} - part of the patient record.</div>}
        </section>
      </div>
    </>
  );
}
