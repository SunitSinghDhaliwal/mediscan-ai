import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, DOC_TITLES, fmtDate, liveEvents } from "../api.js";
import { Alerts, ConfPill, Loading, StatusPill } from "../components/bits.jsx";

function parseRange(r) {
  const m = (r || "").match(/([\d.]+)\s*-\s*([\d.]+)/);
  if (m) return [Number(m[1]), Number(m[2])];
  const lt = (r || "").match(/<\s*([\d.]+)/);
  if (lt) return [null, Number(lt[1])];
  const gt = (r || "").match(/>\s*([\d.]+)/);
  return gt ? [Number(gt[1]), null] : [null, null];
}

export function RecordView({ rec, docLink, actions }) {
  const nav = useNavigate();
  const tests = useMemo(() => {
    const by = {};
    for (const l of rec.lab_results) (by[l.test] = by[l.test] || []).push(l);
    return Object.entries(by).filter(([, v]) => v.length >= 2).sort((a, b) =>
      (b[1].some((x) => x.flag !== "N") - a[1].some((x) => x.flag !== "N")) || b[1].length - a[1].length);
  }, [rec]);
  const [test, setTest] = useState(null);
  const cur = tests.find(([t]) => t === test) || tests[0];
  const p = rec.patient;
  const age = p.dob ? new Date().getFullYear() - Number(p.dob.slice(0, 4)) : null;
  const latest = {};
  for (const v of rec.vitals) latest[v.name] = v;
  const active = [...rec.medications.filter((m) => m.active)
    .sort((a, b) => (b.frequency ? 1 : 0) - (a.frequency ? 1 : 0) || String(b.prescribed_on).localeCompare(String(a.prescribed_on)))
    .reduce((m, x) => (m.has(x.name.toLowerCase()) ? m : m.set(x.name.toLowerCase(), x)), new Map()).values()];
  const allergyNames = new Set(rec.alerts.filter((a) => a.kind === "allergy").flatMap((a) => a.evidence.filter((e) => e.type === "medication").map((e) => e.id)));
  const diag = [...new Map(rec.diagnoses.map((d) => [d.description.toLowerCase(), d])).values()];
  const VITAL = { bp: ["Blood pressure", ""], pulse: ["Pulse", "/min"], temp: ["Temperature", ""], spo2: ["SpO2", ""], sao2: ["SaO2", "%"],
    weight: ["Weight", ""], rr: ["Resp. rate", "/min"], glucose: ["Glucose", "mg/dL"], gcs: ["GCS", ""] };
  const vitalAlert = new Set(rec.alerts.filter((a) => a.kind === "vital").map((a) => a.title.split(" ")[0].toLowerCase()));
  return (
    <>
      <header className="card" style={{ display: "flex", flexWrap: "wrap", gap: 16, justifyContent: "space-between" }}>
        <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
          <div style={{ width: 52, height: 52, borderRadius: 26, background: "var(--accent-soft)", color: "var(--accent)", display: "grid", placeItems: "center", fontWeight: 600, fontSize: 18 }}>
            {p.full_name.split(" ").map((x) => x[0]).slice(0, 2).join("")}
          </div>
          <div>
            <h1 style={{ fontSize: 22 }}>{p.full_name}</h1>
            <div className="muted small" style={{ marginTop: 2 }}>
              {[p.sex, age != null && `${age} y`, p.dob && `DOB ${fmtDate(p.dob)}`].filter(Boolean).join(" · ")} · MRN <span className="mono">{p.mrn}</span>{p.phone ? ` · ${p.phone}` : ""}
            </div>
            <div className="chips" style={{ marginTop: 8 }}>
              {rec.allergies.map((a) => <span key={a.id} className="pill crit">Allergy: {a.substance}</span>)}
              {diag.slice(0, 4).map((d) => <span key={d.id} className="pill info">{d.description}</span>)}
            </div>
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>{actions}</div>
      </header>
      <div className="row">
        <div className="grow">
          <section className="card" aria-label="Clinical alerts">
            <h2 style={{ marginBottom: 12 }}>Clinical alerts <span className="muted small" style={{ fontWeight: 400 }}>· decision support from reviewed documents</span></h2>
            <Alerts alerts={rec.alerts} onEvidence={(d) => nav(docLink(d))} empty="No alerts from the reviewed documents." />
          </section>
          {cur && (
            <section className="card" aria-label="Lab trends">
              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                <h2>Lab trends</h2>
                <div className="chips">
                  {tests.slice(0, 6).map(([t, rows]) => (
                    <button key={t} className={"chip" + (cur[0] === t ? " on" : "")} onClick={() => setTest(t)}>
                      {t}{rows.some((x) => x.flag !== "N") ? " •" : ""}
                    </button>
                  ))}
                </div>
              </div>
              <div style={{ height: 230, marginTop: 14 }}>
                <ResponsiveContainer>
                  <LineChart data={cur[1].map((r) => ({ d: fmtDate(r.collected_on), v: r.value_num }))} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#EEF2F1" />
                    <XAxis dataKey="d" fontSize={12} />
                    <YAxis fontSize={12} domain={["auto", "auto"]} />
                    <Tooltip />
                    {parseRange(cur[1][0].ref_range).map((v, i) => v != null && (
                      <ReferenceLine key={i} y={v} stroke="#2BA597" strokeDasharray="4 4" label={{ value: i ? "upper" : "lower", fontSize: 11, fill: "#0E5E57", position: "right" }} />
                    ))}
                    <Line type="monotone" dataKey="v" stroke={cur[1].some((x) => x.flag !== "N") ? "#B3261E" : "#0E5E57"} strokeWidth={3} dot={{ r: 5 }} name={`${cur[0]} (${cur[1][0].unit || ""})`} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="tiny muted">Reference {cur[1][0].ref_range} {cur[1][0].unit}</div>
            </section>
          )}
          <section className="card" aria-label="Documents">
            <h2 style={{ marginBottom: 8 }}>Documents</h2>
            {rec.documents.length === 0 && <div className="muted small">No documents yet.</div>}
            {rec.documents.map((d) => (
              <div key={d.id} style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", padding: "10px 0", borderTop: "1px solid var(--line-soft)" }}>
                <div style={{ flex: "1 1 240px" }}>
                  <a href={docLink(d.id)} onClick={(e) => { e.preventDefault(); nav(docLink(d.id)); }} style={{ fontWeight: 500 }}>{DOC_TITLES[d.doc_type]}</a>
                  <span className="muted small"> · {d.document_date ? fmtDate(d.document_date) : d.filename}</span>
                </div>
                <StatusPill status={d.status} />
                <span className="small muted" style={{ width: 150, textAlign: "right" }}>{(d.ocr_engine || "").replace(" (cached GPU run)", "")} <ConfPill conf={d.confidence} /></span>
              </div>
            ))}
          </section>
        </div>
        <aside className="side">
          <section className="card" aria-label="Current medications">
            <h2 style={{ marginBottom: 10 }}>Current medications</h2>
            {active.length === 0 && <div className="muted small">None recorded.</div>}
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {active.map((m) => (
                <div key={m.id} style={allergyNames.has(m.id) ? { background: "var(--crit-bg)", padding: 8, borderRadius: 8, color: "#5C1410" } : null}>
                  <div style={{ fontWeight: 500 }}>{m.name}</div>
                  <div className="small" style={{ color: allergyNames.has(m.id) ? "inherit" : "var(--muted)" }}>
                    {[m.generic, m.frequency, m.duration].filter(Boolean).join(" · ")}{allergyNames.has(m.id) ? " · allergy conflict" : ""}
                  </div>
                </div>
              ))}
            </div>
          </section>
          {Object.keys(latest).length > 0 && (
            <section className="card" aria-label="Latest vitals">
              <h2 style={{ marginBottom: 10 }}>Latest vitals</h2>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 10 }}>
                {Object.values(latest).map((v) => (
                  <div key={v.name} style={{ background: vitalAlert.has(v.name) ? "var(--warn-bg)" : "var(--info-bg)", borderRadius: 8, padding: 10 }}>
                    <div className="tiny muted">{VITAL[v.name]?.[0] || v.name}</div>
                    <div style={{ fontSize: 18, fontWeight: 600 }}>{v.value} {/[a-z%]/i.test(v.value) ? "" : VITAL[v.name]?.[1]}</div>
                    <div className="tiny muted">{fmtDate(v.taken_on)}</div>
                  </div>
                ))}
              </div>
            </section>
          )}
          <section className="card" aria-label="Diagnoses">
            <h2 style={{ marginBottom: 10 }}>Diagnoses</h2>
            {diag.length === 0 && <div className="muted small">None recorded.</div>}
            <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 14 }}>
              {diag.map((d) => (
                <div key={d.id} style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span>{d.description}</span><span className="mono tiny muted">{d.icd10 || fmtDate(d.diagnosed_on)}</span>
                </div>
              ))}
            </div>
          </section>
        </aside>
      </div>
    </>
  );
}

export default function PatientPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const [rec, setRec] = useState(null);
  const [err, setErr] = useState("");
  const load = () => api.get(`/api/patients/${id}`).then(setRec).catch((e) => setErr(e.message));
  useEffect(() => { load(); return liveEvents((e) => { if (String(e.patient_id) === id) load(); }); }, [id]);
  const startClaim = async () => {
    try {
      const c = await api.post("/api/claims", { patient_id: Number(id) });
      nav(`/claims/${c.id}`);
    } catch (e) { setErr(e.message); }
  };
  if (err) return <div className="error">{err}</div>;
  if (!rec) return <Loading />;
  return (
    <>
      <div className="small muted"><a href="/" onClick={(e) => { e.preventDefault(); nav("/"); }}>Patients</a> / {rec.patient.full_name}</div>
      <RecordView rec={rec} docLink={(d) => `/documents/${d}`} actions={<>
        <button onClick={startClaim}>Start claim</button>
        <button className="primary" onClick={() => nav(`/upload?patient=${id}`)}>Upload document</button>
      </>} />
    </>
  );
}
