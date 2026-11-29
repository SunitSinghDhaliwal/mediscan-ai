import React, { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, DOC_TITLES, fmtDate, inr, liveEvents } from "../api.js";
import { Alerts, Avatar, Loading, StatusPill } from "../components/bits.jsx";
import { Evidence } from "./Home.jsx";

function parseRange(r) {
  const m = (r || "").match(/([\d.]+)\s*(?:-|to)\s*([\d.]+)/);
  if (m) return [Number(m[1]), Number(m[2])];
  const lt = (r || "").match(/<\s*([\d.]+)/);
  if (lt) return [null, Number(lt[1])];
  const gt = (r || "").match(/>\s*([\d.]+)/);
  return gt ? [Number(gt[1]), null] : [null, null];
}
const DAY = 86400000;
function days(duration) {
  const m = String(duration || "").match(/(\d+)\s*(d|day|w|week|m|month)/i);
  if (!m) return null;
  const n = Number(m[1]);
  return /^w/i.test(m[2]) ? n * 7 : /^m/i.test(m[2]) ? n * 30 : n;
}

/** Medicines as bars across time: when each started and how long it ran. */
function MedTimeline({ meds, flagged }) {
  const rows = useMemo(() => {
    const by = new Map();
    for (const m of meds) {
      if (!m.prescribed_on) continue;
      const k = m.name.toLowerCase();
      const s = new Date(m.prescribed_on).getTime();
      const d = days(m.duration);
      const e = d ? s + d * DAY : m.active ? Date.now() : s + 30 * DAY;
      const cur = by.get(k);
      if (!cur) by.set(k, { name: m.name, s, e, ids: [m.id], active: m.active });
      else { cur.s = Math.min(cur.s, s); cur.e = Math.max(cur.e, e); cur.ids.push(m.id); cur.active ||= m.active; }
    }
    return [...by.values()].sort((a, b) => a.s - b.s);
  }, [meds]);
  if (!rows.length) return <div className="muted">No dated prescriptions yet.</div>;
  const t0 = Math.min(...rows.map((r) => r.s));
  const t1 = Math.max(Date.now(), ...rows.map((r) => r.e));
  const span = Math.max(t1 - t0, DAY);
  const ticks = [];
  const d = new Date(t0); d.setDate(1);
  const step = Math.max(1, Math.ceil(span / (30 * DAY) / 6));
  while (d.getTime() <= t1) { if (d.getTime() >= t0) ticks.push(d.getTime()); d.setMonth(d.getMonth() + step); }
  const pos = (t) => `${((t - t0) / span) * 100}%`;
  return (
    <div style={{ marginTop: 14 }}>
      <div style={{ display: "grid", gridTemplateColumns: "170px 1fr", fontSize: 12.5 }} className="muted">
        <span />
        <div style={{ position: "relative", height: 20, borderBottom: "1px solid var(--line)" }}>
          {ticks.map((t) => <span key={t} style={{ position: "absolute", left: pos(t), whiteSpace: "nowrap" }}>{new Date(t).toLocaleDateString("en-IN", { month: "short", ...(span > 300 * DAY ? { year: "2-digit" } : {}) })}</span>)}
        </div>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "170px 1fr", rowGap: 12, marginTop: 12, alignItems: "center", fontSize: 14 }}>
        {rows.map((r) => {
          const bad = r.ids.some((id) => flagged.has(id));
          return (
            <React.Fragment key={r.name}>
              <span style={{ fontWeight: bad ? 700 : 400, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", paddingRight: 8 }} title={r.name}>{r.name}</span>
              <div style={{ position: "relative", height: 14 }} title={`${fmtDate(r.s)} to ${r.active ? "now" : fmtDate(r.e)}`}>
                <span style={{ position: "absolute", left: pos(r.s), width: `max(10px, ${((Math.min(r.e, t1) - r.s) / span) * 100}%)`, top: 0, bottom: 0, borderRadius: 7,
                  background: bad ? "var(--red-pen)" : r.active ? "var(--pen)" : "#9DB0F2" }} />
              </div>
            </React.Fragment>
          );
        })}
      </div>
      <div className="muted tiny" style={{ marginTop: 12 }}>Dark blue is still being taken, light blue has stopped{flagged.size ? ", red is behind an alert" : ""}.</div>
    </div>
  );
}

export function RecordView({ rec, docLink, actions, claims }) {
  const nav = useNavigate();
  const tests = useMemo(() => {
    const by = {};
    for (const l of rec.lab_results) if (l.value_num != null) (by[l.test] = by[l.test] || []).push(l);
    return Object.entries(by).filter(([, v]) => v.length >= 2)
      .map(([t, v]) => [t, [...v].sort((a, b) => String(a.collected_on).localeCompare(String(b.collected_on)))])
      .sort((a, b) => (b[1].some((x) => x.flag !== "N") - a[1].some((x) => x.flag !== "N")) || b[1].length - a[1].length);
  }, [rec]);
  const [test, setTest] = useState(null);
  const cur = tests.find(([t]) => t === test) || tests[0];
  const p = rec.patient;
  const age = p.dob ? new Date().getFullYear() - Number(p.dob.slice(0, 4)) : null;
  const latest = {};
  for (const v of rec.vitals) latest[v.name] = v;
  const flagged = new Set(rec.alerts.filter((a) => a.severity === "critical" || a.kind === "allergy" || a.kind === "interaction")
    .flatMap((a) => a.evidence.filter((e) => e.type === "medication").map((e) => e.id)));
  const diag = [...new Map(rec.diagnoses.map((d) => [d.description.toLowerCase(), d])).values()];
  const VITAL = { bp: ["Blood pressure", "mmHg"], pulse: ["Pulse", "/min"], temp: ["Temperature", ""], spo2: ["SpO2", "%"], sao2: ["SaO2", "%"],
    weight: ["Weight", "kg"], rr: ["Breathing rate", "/min"], glucose: ["Glucose", "mg/dL"], gcs: ["GCS", ""] };
  const top = rec.alerts[0];
  const range = cur ? parseRange(cur[1][cur[1].length - 1].ref_range) : [null, null];
  const bad = cur && cur[1].some((x) => x.flag !== "N");
  const docs = [...rec.documents].sort((a, b) => String(b.document_date || b.created_at).localeCompare(String(a.document_date || a.created_at)));
  return (
    <>
      <div className="head">
        <div className="row" style={{ gap: 18, flexWrap: "nowrap" }}>
          <Avatar name={p.full_name} size={64} tone={rec.alerts.some((a) => a.severity === "critical") ? "red" : "green"} />
          <div>
            <h1>{p.full_name}</h1>
            <div className="muted" style={{ marginTop: 6 }}>
              {[p.sex === "F" ? "Female" : p.sex === "M" ? "Male" : p.sex, age != null && `${age} years`, p.dob && `born ${fmtDate(p.dob)}`, p.phone].filter(Boolean).join(", ")}
            </div>
          </div>
        </div>
        {actions && <div className="row">{actions}</div>}
      </div>
      {(rec.allergies.length > 0 || diag.length > 0) && (
        <div className="row" style={{ marginTop: -10 }}>
          {[...new Map(rec.allergies.map((a) => [a.substance.toLowerCase(), a])).values()].map((a) => <span key={a.id} className="pill crit">Allergic to {a.substance.toLowerCase()}</span>)}
          {diag.slice(0, 5).map((d) => <span key={d.id} className="pill info">{d.description}</span>)}
        </div>
      )}

      <div className="grid-2">
        <div className="stack">
          <section className="panel" aria-label="Alerts">
            <h2>{rec.alerts.length ? "What needs attention" : "Nothing flagged"}</h2>
            {top?.evidence?.some((e) => e.box) && (
              <div style={{ margin: "18px 0 6px" }}><Evidence alert={top} onOpen={(d) => nav(docLink(d))} /></div>
            )}
            <div style={{ marginTop: 10 }}>
              <Alerts alerts={rec.alerts} onEvidence={(d) => nav(docLink(d))} empty="No allergy clashes, interactions or worrying results in the signed-off papers." />
            </div>
          </section>

          <section className="panel" aria-label="Medicines over time">
            <div className="panel-head"><h2>Medicines over time</h2><span className="muted small">From {new Set(rec.medications.map((m) => m.document_id)).size} papers</span></div>
            <MedTimeline meds={rec.medications} flagged={flagged} />
          </section>

          {cur && (
            <section className="panel" aria-label="Results">
              <div className="panel-head">
                <h2>Results</h2>
                <div className="seg" style={{ flexWrap: "wrap" }}>
                  {tests.slice(0, 5).map(([t, rows]) => (
                    <button key={t} className={cur[0] === t ? "on" : ""} onClick={() => setTest(t)}>
                      {t}{rows.some((x) => x.flag !== "N") ? <span style={{ color: "var(--red-pen)" }}> &#9679;</span> : null}
                    </button>
                  ))}
                </div>
              </div>
              <div className="spread" style={{ marginTop: 16, alignItems: "baseline" }}>
                <span className="muted">{cur[0]}{cur[1][0].unit ? `, ${cur[1][0].unit}` : ""}</span>
                <b style={{ fontSize: 30, letterSpacing: "-.03em", color: bad ? "var(--red)" : "var(--text)" }}>{cur[1][cur[1].length - 1].value_num}</b>
              </div>
              <div style={{ height: 220, marginTop: 6 }}>
                <ResponsiveContainer>
                  <LineChart data={cur[1].map((r) => ({ d: fmtDate(r.collected_on), v: r.value_num }))} margin={{ top: 10, right: 10, left: -18, bottom: 0 }}>
                    <CartesianGrid stroke="#E8EBE6" vertical={false} />
                    {(range[0] != null || range[1] != null) && <ReferenceArea y1={range[0] ?? 0} y2={range[1] ?? undefined} fill="#DDEFE3" fillOpacity={0.8} ifOverflow="extendDomain" />}
                    <XAxis dataKey="d" fontSize={12} tickLine={false} axisLine={{ stroke: "#D8DCD6" }} />
                    <YAxis fontSize={12} domain={["auto", "auto"]} tickLine={false} axisLine={false} />
                    <Tooltip contentStyle={{ borderRadius: 10, border: "1px solid #D8DCD6", fontFamily: "inherit" }} />
                    <Line type="monotone" dataKey="v" name={cur[0]} stroke={bad ? "#D3261C" : "#2341D6"} strokeWidth={2.5} dot={{ r: 4, strokeWidth: 0, fill: bad ? "#D3261C" : "#2341D6" }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="muted tiny">Green band is the normal range{cur[1][0].ref_range ? `, ${cur[1][0].ref_range}` : ""}.</div>
            </section>
          )}
        </div>

        <aside className="stack">
          <section className="panel">
            <h2>Papers on file</h2>
            <div className="stack tight" style={{ marginTop: 16 }}>
              {docs.slice(0, 6).map((d, i) => (
                <Link key={d.id} to={docLink(d.id)} className="row" style={{ gap: 14, textDecoration: "none", flexWrap: "nowrap" }}>
                  <span className="thumb" style={{ transform: `rotate(${i % 2 ? 1.5 : -2}deg)` }} />
                  <span style={{ minWidth: 0 }}><b>{DOC_TITLES[d.doc_type]}</b>
                    <span className="muted small" style={{ display: "block" }}>{d.document_date ? fmtDate(d.document_date) : d.filename}</span>
                    {d.status === "approved" ? <span className="small" style={{ color: "var(--ok)" }}>Signed off</span> : <StatusPill status={d.status} />}</span>
                </Link>
              ))}
              {docs.length === 0 && <div className="muted">No papers yet.</div>}
            </div>
            {docs.length > 6 && <div className="muted small" style={{ marginTop: 14 }}>And {docs.length - 6} older papers.</div>}
          </section>

          {Object.keys(latest).length > 0 && (
            <section className="panel">
              <h2>Latest vitals</h2>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "16px 12px", marginTop: 14 }}>
                {Object.values(latest).map((v) => (
                  <div key={v.name}>
                    <div className="muted small">{VITAL[v.name]?.[0] || v.name}</div>
                    <div><b style={{ fontSize: 21, letterSpacing: "-.02em" }}>{v.value}</b> <span className="muted small">{/[a-z%°]/i.test(v.value) ? "" : VITAL[v.name]?.[1]}</span></div>
                  </div>
                ))}
              </div>
              <div className="muted tiny" style={{ marginTop: 12 }}>From {fmtDate(Object.values(latest).map((v) => v.taken_on).sort().pop())}</div>
            </section>
          )}

          <section className="panel">
            <h2>Diagnoses</h2>
            <div className="ruled">
              {diag.map((d) => <div key={d.id}><span>{d.description}</span><span className="muted small">{d.icd10 || fmtDate(d.diagnosed_on)}</span></div>)}
              {diag.length === 0 && <div className="muted">None recorded.</div>}
            </div>
          </section>

          {claims && claims.length > 0 && (
            <section className="panel tint">
              <h2>Insurance claims</h2>
              <div className="ruled">
                {claims.map((c) => (
                  <Link key={c.id} to={`/claims/${c.id}`}><span><b>{c.claim_no}</b><span className="muted small" style={{ display: "block" }}>{c.title || "Draft"}</span></span>
                    <span style={{ textAlign: "right" }}><StatusPill status={c.status} claim /><span className="small muted" style={{ display: "block", marginTop: 4 }}>{inr(c.approved_amount ?? c.claimed_amount)}</span></span></Link>
                ))}
              </div>
            </section>
          )}
        </aside>
      </div>
    </>
  );
}

export default function PatientPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const [rec, setRec] = useState(null);
  const [claims, setClaims] = useState([]);
  const [err, setErr] = useState("");
  const load = () => {
    api.get(`/api/patients/${id}`).then(setRec).catch((e) => setErr(e.message));
    api.get("/api/claims").then((cs) => setClaims(cs.filter((c) => String(c.patient_id) === id))).catch(() => {});
  };
  useEffect(() => { load(); return liveEvents((e) => { if (String(e.patient_id) === id) load(); }); }, [id]);
  const startClaim = async () => {
    try {
      const c = await api.post("/api/claims", { patient_id: Number(id) });
      nav(`/claims/${c.id}`);
    } catch (e) { setErr(e.message); }
  };
  if (err) return <div className="notice crit">{err}</div>;
  if (!rec) return <Loading />;
  return (
    <>
      <div className="crumbs"><Link to="/patients">Patients</Link> / {rec.patient.full_name}</div>
      <RecordView rec={rec} docLink={(d) => `/documents/${d}`} claims={claims} actions={<>
        <button onClick={startClaim}>Start a claim</button>
        <button className="primary" onClick={() => nav(`/upload?patient=${id}`)}>Upload a paper</button>
      </>} />
    </>
  );
}
