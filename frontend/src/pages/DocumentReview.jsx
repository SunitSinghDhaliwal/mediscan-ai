import React, { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, DOC_TITLES, fmtDate, liveEvents } from "../api.js";
import { useUser } from "../App.jsx";
import { DocImage, engineName, Loading, StatusPill } from "../components/bits.jsx";

const fmtVal = (v) => (Array.isArray(v) ? v.join(", ") : v == null ? "" : typeof v === "number" ? v.toLocaleString("en-IN") : String(v));
const TABLE_TITLES = { medications: "Medicines", results: "Results", items: "Bill items", diagnoses: "Diagnoses" };
const TABLE_COLS = {
  medications: [["name", "Medicine"], ["strength", "Strength"], ["frequency", "When"], ["duration", "For"]],
  results: [["test", "Test"], ["value", "Result"], ["unit", "Unit"], ["ref_range", "Normal range"], ["flag", ""]],
  items: [["item", "Item"], ["qty", "Qty"], ["rate", "Rate"], ["amount", "Amount"]],
  diagnoses: [["description", "Diagnosis"]],
};

function TableBlock({ name, rows }) {
  const cols = TABLE_COLS[name];
  if (!rows?.length || !cols) return null;
  return (
    <div style={{ marginTop: 22 }}>
      <div className="spread"><h3>{TABLE_TITLES[name]}</h3><span className="muted small">{rows.length}</span></div>
      <div className="table-wrap">
        <table className="list" style={{ fontSize: 14, marginTop: 8 }}>
          <thead><tr>{cols.map(([k, l]) => <th key={k}>{l}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => (
            <tr key={i}>{cols.map(([k]) => (
              <td key={k} style={{ color: k === "flag" && r[k] && r[k] !== "N" ? "var(--red)" : k === cols[0][0] ? "var(--pen)" : undefined,
                fontWeight: k === cols[0][0] || (k === "flag" && r[k] !== "N") ? 600 : 400, textAlign: k === "amount" || k === "rate" ? "right" : undefined }}>
                {k === "flag" ? (r[k] === "H" ? "High" : r[k] === "L" ? "Low" : "") : fmtVal(r[k])}
              </td>
            ))}</tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  );
}

function why(f, row) {
  if (row.status === "corrected") return `Changed by ${row.reviewed_by || "a reviewer"}.`;
  if (f.corrected && f.raw) return `"${f.raw}" didn't match anything, so it was matched to the closest known name. Check it's right.`;
  if (f.note) return `${f.note}. Check the spelling against the scan.`;
  if (f.valid === false) return "This doesn't look like a valid value for this field. Check it against the scan.";
  if (row.confidence < 0.5) return "The writing here was hard to read.";
  if (row.confidence < 0.8) return "Read with some doubt. A quick look is enough.";
  return "Read cleanly.";
}

export default function DocumentReview({ readOnly }) {
  const { id } = useParams();
  const { user } = useUser();
  const nav = useNavigate();
  const [doc, setDoc] = useState(null);
  const [err, setErr] = useState("");
  const [sel, setSel] = useState(null);
  const [editing, setEditing] = useState(null);
  const [patients, setPatients] = useState([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const canEdit = !readOnly && (user.role === "clinician" || user.role === "admin");

  const load = () => api.get(`/api/documents/${id}`).then(setDoc).catch((e) => setErr(e.message));
  useEffect(() => {
    setSel(null); setEditing(null); setMsg("");
    load();
    if (canEdit) api.get("/api/patients?limit=200").then(setPatients).catch(() => {});
    return liveEvents((e) => { if (String(e.id) === id && e.type === "document") load(); });
  }, [id]);

  const ext = doc?.extraction || {};
  const rows = useMemo(() => (doc?.fields || []).filter((f) => !f.key.startsWith("vitals.") && !f.key.startsWith("iv.") && !/\.\d+$/.test(f.key)
    && !(ext.fields?.[f.key]?.options)), [doc]);
  const conf = (r) => (r.status === "accepted" || r.status === "corrected" ? 1 : r.confidence);
  const all = (doc?.fields || []).filter((f) => !(ext.fields?.[f.key]?.options));
  const toCheck = all.filter((r) => r.status === "pending" && r.confidence < 0.8);
  const clean = rows.filter((r) => !toCheck.includes(r));
  useEffect(() => { if (doc && !sel) setSel((toCheck[0] || rows[0])?.key || null); }, [doc]);

  if (err) return <div className="notice crit">{err}</div>;
  if (!doc) return <Loading what="Loading the paper" />;
  const processing = ["queued", "ocr_running", "extracting"].includes(doc.status);
  const byKey = Object.fromEntries((doc.fields || []).map((f) => [f.key, f]));
  const boxes = [];
  for (const [k, f] of Object.entries(ext.fields || {})) {
    if (f.options) {
      for (const o of f.options) if (o.checked && o.box) boxes.push({ key: `${k}:${o.option}`, label: f.label || k, value: o.option, box: o.box, cls: "tick" });
    } else if (f.box && byKey[k]) {
      const c = conf(byKey[k]);
      boxes.push({ key: k, label: f.label || k, value: fmtVal(byKey[k].value), box: f.box, cls: c < 0.5 ? "bad" : c < 0.8 ? "low" : "ok" });
    }
  }
  const total = all.length;
  const done = total - toCheck.length;
  const selRow = sel ? byKey[sel] : null;
  const selExt = sel ? ext.fields?.[sel] || {} : {};
  const name = ext.fields?.patient_name?.value || ext.fields?.name?.value || ext.fields?.child_name?.value
    || [ext.fields?.first?.value, ext.fields?.last?.value].filter(Boolean).join(" ");
  const linked = patients.find((p) => p.id === doc.patient_id);

  const review = async (row, status, value) => {
    setBusy(true); setMsg("");
    try {
      await api.patch(`/api/documents/${id}/fields/${row.id}`, value === undefined ? { status } : { status, value });
      setEditing(null);
      await load();
      const next = toCheck.find((r) => r.key !== row.key);
      if (next) setSel(next.key);
    } catch (e) { setMsg(e.message); } finally { setBusy(false); }
  };
  const act = async (path) => {
    setBusy(true); setMsg("");
    try { await api.post(path); await load(); return true; } catch (e) { setMsg(e.message); return false; } finally { setBusy(false); }
  };
  const linkPatient = async (pid) => {
    try { await api.patch(`/api/documents/${id}`, { patient_id: pid ? Number(pid) : null }); load(); } catch (e) { setMsg(e.message); }
  };
  const createPatient = async () => {
    try {
      const pre = await api.get(`/api/documents/${id}/patient-prefill`);
      if (!pre.full_name) return setMsg("There's no readable name on this paper. Add the patient from the Patients page.");
      const p = await api.post("/api/patients", { full_name: pre.full_name, dob: pre.dob, sex: pre.sex, phone: pre.phone });
      setPatients(await api.get("/api/patients?limit=200"));
      await linkPatient(p.id);
    } catch (e) { setMsg(e.message); }
  };
  const tone = selRow ? (conf(selRow) < 0.5 ? "bad" : conf(selRow) < 0.8 ? "warn" : "") : "";
  const paperVal = selRow ? (selRow.status === "corrected" ? selRow.original : selExt.raw ?? selRow.original ?? selRow.value) : null;

  return (
    <>
      <div className="head" style={{ alignItems: "center" }}>
        <div>
          <div className="crumbs">
            {canEdit ? <Link to="/review">Papers to check</Link> : <a href="#" onClick={(e) => { e.preventDefault(); nav(-1); }}>Back</a>}
            {doc.patient_id && canEdit && <> / <Link to={`/patients/${doc.patient_id}`}>{linked?.full_name || "Patient record"}</Link></>}
          </div>
          <h1 style={{ fontSize: "clamp(26px, 2.6vw, 36px)", marginTop: 8 }}>
            {[name || linked?.full_name, (DOC_TITLES[doc.doc_type] || "Paper").toLowerCase(), doc.document_date && fmtDate(doc.document_date)].filter(Boolean).join(", ").replace(/^./, (c) => c.toUpperCase())}
          </h1>
          <div className="row small muted" style={{ marginTop: 8, gap: 14 }}>
            <StatusPill status={doc.status} />
            {doc.ocr_engine && <span>Read by {engineName(doc.ocr_engine)}{doc.ocr_ms ? ` in ${(doc.ocr_ms / 1000).toFixed(1)} s` : ""}</span>}
            {ext.pages > 1 && <span>{ext.pages} pages</span>}
            {ext.pages_total > ext.pages && <span style={{ color: "var(--amber)" }}>Only the first {ext.pages} of {ext.pages_total} pages were read</span>}
            {ext.tables?.registration?.[0]?.matched > 0 && <span>Form layout matched on {ext.tables.registration[0].matched} printed labels</span>}
          </div>
        </div>
        {canEdit && doc.status === "needs_review" && (
          <div className="row" style={{ gap: 18 }}>
            {total > 0 && (
              <div style={{ width: 220 }}>
                <div className="spread small"><span><b>{done} of {total}</b> fields checked</span><span className="muted">{toCheck.length} left</span></div>
                <div className="bar" style={{ marginTop: 7 }}><div style={{ width: `${(done / total) * 100}%`, background: "var(--pen)" }} /></div>
              </div>
            )}
            <button className="primary" disabled={busy || !doc.patient_id || toCheck.length > 0}
              title={!doc.patient_id ? "Match this paper to a patient first"
                : toCheck.length ? "Values read with low confidence must be confirmed, corrected or rejected first" : ""}
              onClick={async () => { if (await act(`/api/documents/${id}/approve`)) nav(`/patients/${doc.patient_id}`); }}>
              {toCheck.length ? `Check ${toCheck.length} more to sign off` : "Sign off and add to record"}
            </button>
          </div>
        )}
      </div>

      {processing && <div className="notice info">Reading this paper now. The page fills in when it's done.</div>}
      {doc.status === "failed" && <div className="notice crit spread"><span>Couldn't read this paper: {doc.error}</span>{canEdit && <button className="small" onClick={() => act(`/api/documents/${id}/retry`)}>Try again</button>}</div>}
      {doc.status === "approved" && <div className="notice ok">Signed off{doc.reviewed_at ? ` on ${fmtDate(doc.reviewed_at)}` : ""}. It's part of the patient record.</div>}
      {msg && <div className="notice crit" role="alert">{msg}</div>}

      <div className="grid-2" style={{ gridTemplateColumns: "minmax(0, 1.25fr) minmax(360px, 1fr)" }}>
        <section className="scan-stage" aria-label="Scanned page">
          <div className="legend">
            <span><i style={{ borderColor: "var(--pen)" }} />Read</span>
            <span><i style={{ borderColor: "var(--amber-pen)" }} />Check this</span>
            <span><i style={{ borderColor: "var(--red-pen)" }} />Hard to read</span>
            {boxes.some((b) => b.cls === "tick") && <span><i style={{ borderColor: "var(--ok)" }} />Ticked box</span>}
          </div>
          <DocImage docId={id} width={ext.width} height={ext.height} boxes={boxes} focus={sel} onBox={(k) => { if (byKey[k]) { setSel(k); setEditing(null); } }} />
        </section>

        <aside className="stack tight" aria-label="What was read">
          {canEdit && (
            <section className="panel" style={{ padding: "18px 20px" }}>
              <label className="field">Patient
                <select value={doc.patient_id || ""} onChange={(e) => linkPatient(e.target.value)}>
                  <option value="">Not matched yet</option>
                  {patients.map((p) => <option key={p.id} value={p.id}>{p.full_name}{p.dob ? `, born ${fmtDate(p.dob)}` : ""}</option>)}
                </select>
              </label>
              {!doc.patient_id && (
                <div className="spread small" style={{ marginTop: 10 }}>
                  <span className="muted">{doc.match_note || "No patient with this name and date of birth."}</span>
                  <button className="small" onClick={createPatient}>New patient from this paper</button>
                </div>
              )}
              {doc.patient_id && doc.match_note && <div className="muted small" style={{ marginTop: 8 }}>Matched automatically: {doc.match_note}</div>}
            </section>
          )}

          {selRow && (
            <section className={`focus-card ${tone}`} aria-live="polite">
              <div className="spread"><h3>{selRow.label || selExt.label || sel}</h3>
                {selRow.status === "pending" ? <span className={`pill ${tone === "bad" ? "crit" : tone === "warn" ? "warn" : "ink"}`}>{tone === "bad" ? "Hard to read" : tone === "warn" ? "Check this" : "Read cleanly"}</span>
                  : <span className="pill ok">{selRow.status === "corrected" ? "Corrected" : selRow.status === "accepted" ? "Confirmed" : "Removed"}</span>}
              </div>
              <div className="compare">
                <div><div className="lbl">On the paper</div><div className="hand" style={{ fontSize: 21, marginTop: 4, lineHeight: 1.1, wordBreak: "break-word" }}>{fmtVal(paperVal) || "-"}</div></div>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#5A615E" strokeWidth="2" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
                <div className="saved">
                  <div className="lbl">Saved as</div>
                  {editing === sel ? (
                    <form onSubmit={(e) => { e.preventDefault(); review(selRow, "corrected", e.target.v.value); }} style={{ marginTop: 4 }}>
                      <label className="sr" htmlFor="edit-v">New value</label>
                      <input id="edit-v" name="v" autoFocus defaultValue={fmtVal(selRow.value)} style={{ height: 38 }} />
                      <div className="row" style={{ marginTop: 8 }}><button className="small primary" disabled={busy}>Save</button><button type="button" className="small" onClick={() => setEditing(null)}>Cancel</button></div>
                    </form>
                  ) : (
                    <div style={{ fontSize: 19, fontWeight: 700, marginTop: 2, color: "var(--pen)", wordBreak: "break-word", textDecoration: selRow.status === "rejected" ? "line-through" : undefined }}>{fmtVal(selRow.value) || "-"}</div>
                  )}
                </div>
              </div>
              <p className="muted small" style={{ marginTop: 10 }}>{why(selExt, selRow)}</p>
              {canEdit && doc.status === "needs_review" && editing !== sel && (
                <div className="row" style={{ marginTop: 12 }}>
                  {selRow.status === "pending" && <button className="small primary" disabled={busy} onClick={() => review(selRow, "accepted")}>Looks right</button>}
                  <button className="small" disabled={busy} onClick={() => setEditing(sel)}>Edit value</button>
                  {selRow.status !== "rejected" && <button className="small" disabled={busy} onClick={() => review(selRow, "rejected")}>Not on the paper</button>}
                </div>
              )}
            </section>
          )}

          <section className="panel" style={{ padding: "20px 22px" }}>
            {toCheck.length > 0 && (
              <>
                <h3>Still to check</h3>
                <div style={{ marginTop: 8 }}>
                  {toCheck.map((r) => (
                    <div key={r.key} className={`frow ${r.confidence < 0.5 ? "bad" : "low"} ${sel === r.key ? "sel" : ""}`} onClick={() => { setSel(r.key); setEditing(null); }}>
                      <span className="k">{r.label || r.key}</span><span className="v">{fmtVal(r.value) || "-"}</span>
                      <span className="small" style={{ color: r.confidence < 0.5 ? "var(--red)" : "var(--amber)", fontWeight: 600 }}>{r.confidence < 0.5 ? "Hard to read" : "Check"}</span>
                    </div>
                  ))}
                </div>
                <div style={{ height: 18 }} />
              </>
            )}
            <div className="spread"><h3>{toCheck.length ? "Read cleanly" : "Everything that was read"}</h3><span className="muted small">{clean.length}</span></div>
            <div style={{ marginTop: 6 }}>
              {clean.map((r) => (
                <div key={r.key} className={`frow ${sel === r.key ? "sel" : ""}`} onClick={() => { setSel(r.key); setEditing(null); }}>
                  <span className="k">{r.label || r.key}</span>
                  <span className={`v ${r.status === "rejected" ? "struck" : ""}`}>{fmtVal(r.value) || "-"}</span>
                  <span className="tiny muted">{r.status === "corrected" ? "Corrected" : r.status === "accepted" ? "Confirmed" : ""}</span>
                </div>
              ))}
              {total === 0 && <div className="muted">{processing ? "Reading" : "No fields were found on this paper."}</div>}
            </div>
            {Object.entries(ext.fields || {}).some(([, f]) => f.options) && (
              <div style={{ marginTop: 22 }}>
                <h3>Ticked boxes</h3>
                <div className="ruled">
                  {Object.entries(ext.fields).filter(([, f]) => f.options).map(([k, f]) => (
                    <div key={k}><span className="muted">{f.label || k.replaceAll("_", " ")}</span>
                      <span className="ink" style={{ fontWeight: 600, textAlign: "right" }}>{f.options.filter((o) => o.checked).map((o) => o.option).join(", ") || <span className="muted">none ticked</span>}</span></div>
                  ))}
                </div>
              </div>
            )}
            {Object.keys(byKey).some((k) => k.startsWith("vitals.")) && (
              <div style={{ marginTop: 22 }}>
                <h3>Vital signs</h3>
                <div className="table-wrap"><table className="list" style={{ fontSize: 14, marginTop: 8 }}>
                  <thead><tr><th /><th>1st</th><th>2nd</th><th>3rd</th></tr></thead>
                  <tbody>{["time", "temp", "pulse", "bp", "rr", "sao2", "glucose", "gcs"].filter((v) => [1, 2, 3].some((i) => byKey[`vitals.${v}.${i}`])).map((v) => (
                    <tr key={v}><td className="muted">{{ time: "Time", temp: "Temp", pulse: "Pulse", bp: "BP", rr: "Breathing", sao2: "SaO2", glucose: "Glucose", gcs: "GCS" }[v]}</td>
                      {[1, 2, 3].map((i) => { const r = byKey[`vitals.${v}.${i}`]; return (
                        <td key={i} onClick={() => r && setSel(r.key)} style={{ cursor: r ? "pointer" : undefined, fontWeight: 600, color: r && r.status === "pending" && r.confidence < 0.8 ? "var(--amber)" : "var(--pen)" }}>{r ? fmtVal(r.value) : ""}</td>); })}</tr>
                  ))}</tbody>
                </table></div>
              </div>
            )}
            {Object.entries(ext.tables || {}).map(([n, rs]) => <TableBlock key={n} name={n} rows={rs} />)}
            {canEdit && doc.status === "needs_review" && clean.some((r) => r.status === "pending") && (
              <button className="small" style={{ marginTop: 18 }} disabled={busy} onClick={() => act(`/api/documents/${id}/accept-all`)}>Confirm all clean fields</button>
            )}
          </section>
        </aside>
      </div>
    </>
  );
}
