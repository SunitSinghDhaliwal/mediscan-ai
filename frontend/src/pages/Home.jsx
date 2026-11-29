import React, { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, DOC_TITLES, fmtDate, liveEvents } from "../api.js";
import { useUser } from "../App.jsx";
import { Alerts, Avatar, Loading, ScanSnippet } from "../components/bits.jsx";

const WORDS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
const word = (n) => WORDS[n] || String(n);
const age = (dob) => (dob ? new Date().getFullYear() - Number(dob.slice(0, 4)) : null);

/** Scan snippets for the evidence behind one alert. */
export function Evidence({ alert, onOpen, max = 2 }) {
  const seen = new Set();
  const ev = (alert?.evidence || []).filter((e) => e.box && e.document_id && !seen.has(e.document_id) && seen.add(e.document_id)).slice(0, max);
  if (!ev.length) return null;
  return (
    <div style={{ display: "grid", gridTemplateColumns: `repeat(${ev.length}, minmax(0, 1fr))`, gap: 22 }}>
      {ev.map((e, i) => (
        <ScanSnippet key={i} docId={e.document_id} box={e.box} width={e.width} height={e.height} tilt={i % 2 ? 0.8 : -1}
          caption={`${DOC_TITLES[e.doc_type] || "Scan"}${e.date ? `, ${fmtDate(e.date)}` : ""}`} onClick={() => onOpen(e.document_id)} />
      ))}
    </div>
  );
}

export default function Today() {
  const { user } = useUser();
  const nav = useNavigate();
  const [patients, setPatients] = useState(null);
  const [docs, setDocs] = useState([]);
  const [focus, setFocus] = useState([]);
  const [signing, setSigning] = useState(null);
  const load = () => {
    api.get("/api/patients/overview").then(setPatients);
    api.get("/api/documents?limit=500").then(setDocs);
  };
  useEffect(() => { load(); return liveEvents(() => load()); }, []);

  const urgent = useMemo(() => (patients || []).filter((p) => p.critical > 0).sort((a, b) => b.critical - a.critical), [patients]);
  const watch = useMemo(() => (patients || []).filter((p) => !p.critical && p.major > 0), [patients]);
  const ids = urgent.slice(0, 2).map((p) => p.id).join(",");
  useEffect(() => {
    if (!ids) return setFocus([]);
    Promise.all(ids.split(",").map((id) => api.get(`/api/patients/${id}`))).then(setFocus).catch(() => {});
  }, [ids]);

  if (!patients) return <Loading />;
  const waiting = docs.filter((d) => d.status === "needs_review");
  const clean = waiting.filter((d) => !d.low_conf_fields && d.patient_id);
  const toCheck = waiting.length - clean.length;
  const unlinked = waiting.filter((d) => !d.patient_id);
  const first = focus[0];
  const second = focus[1];
  const topAlert = (rec) => rec?.alerts.find((a) => a.severity === "critical") || rec?.alerts[0];

  const signClean = async () => {
    setSigning(0);
    for (let i = 0; i < clean.length; i++) {
      try { await api.post(`/api/documents/${clean[i].id}/approve`); } catch { /* left in the queue */ }
      setSigning(i + 1);
    }
    setSigning(null);
    load();
  };

  return (
    <>
      <div className="head">
        <div>
          <div className="kicker">{new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })}</div>
          <h1 style={{ maxWidth: "16em" }}>
            {urgent.length ? `${word(urgent.length)} ${urgent.length === 1 ? "patient needs" : "patients need"} a decision today.` : "Nothing urgent today."}
          </h1>
        </div>
        <Link className="btn primary" to="/upload">Upload papers</Link>
      </div>

      <div className="grid-2">
        <div className="stack">
          {first ? (
            <section className="panel" aria-label={first.patient.full_name}>
              <div className="panel-head">
                <div className="row" style={{ gap: 14 }}>
                  <Avatar name={first.patient.full_name} tone="red" />
                  <div><h2 style={{ fontSize: 26 }}>{first.patient.full_name}{age(first.patient.dob) ? `, ${age(first.patient.dob)}` : ""}</h2>
                    <div className="muted small">{first.diagnoses.slice(0, 3).map((d) => d.description).join(", ") || `MRN ${first.patient.mrn.slice(0, 8)}`}</div></div>
                </div>
                <Link className="link" to={`/patients/${first.patient.id}`}>Open record</Link>
              </div>
              <p style={{ fontSize: 20, lineHeight: 1.4, marginTop: 18, color: "var(--red)", fontWeight: 700, maxWidth: "30em" }}>{topAlert(first).title}</p>
              <p className="muted" style={{ marginTop: 6, maxWidth: "44em" }}>{topAlert(first).detail}</p>
              <div style={{ marginTop: 24 }}><Evidence alert={topAlert(first)} onOpen={(d) => nav(`/documents/${d}`)} /></div>
              {first.alerts.length > 1 && (
                <div style={{ marginTop: 26 }}>
                  <h3 style={{ marginBottom: 6 }}>Also on {first.patient.full_name.split(" ")[0]}'s record</h3>
                  <Alerts alerts={first.alerts.filter((a) => a !== topAlert(first))} limit={3} />
                </div>
              )}
            </section>
          ) : (
            <section className="panel tint">
              <h2>No allergy clashes or critical results.</h2>
              <p className="muted" style={{ marginTop: 8 }}>Alerts show up here as soon as a reviewed paper raises one.</p>
            </section>
          )}
          {unlinked.length > 0 && (
            <div className="notice warn spread">
              <span>{unlinked.length} {unlinked.length === 1 ? "paper doesn't" : "papers don't"} match a patient yet.</span>
              <Link className="link" to={`/documents/${unlinked[0].id}`}>Match {unlinked.length === 1 ? "it" : "the first one"}</Link>
            </div>
          )}
        </div>

        <div className="stack">
          {second && (
            <section className="panel tint">
              <div className="spread"><h2>{second.patient.full_name}{age(second.patient.dob) ? `, ${age(second.patient.dob)}` : ""}</h2>
                <Link className="link" to={`/patients/${second.patient.id}`}>Open</Link></div>
              <p style={{ marginTop: 8, fontWeight: 700, color: "var(--red)" }}>{topAlert(second).title}</p>
              <p className="muted" style={{ marginTop: 4 }}>{topAlert(second).detail}</p>
              {topAlert(second).evidence?.some((e) => e.box) && <div style={{ marginTop: 16 }}><Evidence alert={topAlert(second)} max={1} onOpen={(d) => nav(`/documents/${d}`)} /></div>}
            </section>
          )}
          {urgent.length > 2 && (
            <section>
              <h2>Also urgent</h2>
              <div className="ruled">{urgent.slice(2).map((p) => (
                <Link key={p.id} to={`/patients/${p.id}`}><span>{p.full_name}</span><span className="red small" style={{ textAlign: "right" }}>{p.top_alert}</span></Link>
              ))}</div>
            </section>
          )}
          <section>
            <h2>Worth a look</h2>
            <div className="ruled">
              {watch.map((p) => (
                <Link key={p.id} to={`/patients/${p.id}`}><span>{p.full_name}</span><span style={{ color: "var(--amber)", textAlign: "right" }} className="small">{p.top_alert}</span></Link>
              ))}
              {watch.length === 0 && <div className="muted">No interactions or results to look at.</div>}
            </div>
          </section>
          <section className="panel dark">
            <div className="spread"><h2>{waiting.length} {waiting.length === 1 ? "paper" : "papers"} to sign off</h2><Link className="link" style={{ color: "#fff" }} to="/review">Review</Link></div>
            {waiting.length > 0 && (
              <>
                <div className="meter" style={{ marginTop: 16 }}>
                  <span style={{ flex: clean.length || 0.001, background: "var(--ok-bright)" }} />
                  <span style={{ flex: toCheck || 0.001, background: "#FFC870" }} />
                </div>
                <div className="row small" style={{ gap: 20, marginTop: 10, color: "#B5BBB8" }}>
                  <span><b style={{ color: "#fff" }}>{clean.length}</b> read cleanly</span>
                  <span><b style={{ color: "#fff" }}>{toCheck}</b> need a value checked or a patient matched</span>
                </div>
                {clean.length > 0 && (
                  <button className="light" style={{ marginTop: 18 }} disabled={signing !== null} onClick={signClean}>
                    {signing !== null ? `Signing off ${signing} of ${clean.length}` : `Sign off the ${clean.length} clean ${clean.length === 1 ? "paper" : "papers"}`}
                  </button>
                )}
              </>
            )}
            {waiting.length === 0 && <p style={{ color: "#B5BBB8", marginTop: 8 }}>Everything read so far is signed off.</p>}
          </section>
        </div>
      </div>
    </>
  );
}
