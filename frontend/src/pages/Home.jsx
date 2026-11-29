import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ago, api, liveEvents } from "../api.js";
import { useUser } from "../App.jsx";
import { Loading, Stat } from "../components/bits.jsx";

export default function Home() {
  const { user } = useUser();
  const nav = useNavigate();
  const [patients, setPatients] = useState(null);
  const [sys, setSys] = useState(null);
  const [docs, setDocs] = useState([]);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("alerts");
  const load = () => {
    api.get("/api/patients/overview").then(setPatients);
    api.get("/api/system/status").then(setSys);
    api.get("/api/documents?unassigned=true").then(setDocs);
  };
  useEffect(() => { load(); return liveEvents(() => load()); }, []);

  const list = useMemo(() => {
    if (!patients) return [];
    let l = [...patients].sort((a, b) => b.critical - a.critical || b.major - a.major || b.alerts - a.alerts);
    if (filter === "alerts") l = l.filter((p) => p.critical + p.major > 0);
    const n = q.trim().toLowerCase();
    if (n) l = l.filter((p) => p.full_name.toLowerCase().includes(n) || p.mrn.toLowerCase().includes(n));
    return l;
  }, [patients, q, filter]);
  if (!patients) return <Loading />;
  const crit = patients.reduce((s, p) => s + p.critical, 0);
  const first = user.full_name.replace(/^Dr\.\s*/, "").split(" ")[0];
  const unmatched = docs.filter((d) => d.status === "needs_review");
  return (
    <>
      <div className="topbar" style={{ paddingRight: 60 }}>
        <div>
          <div className="muted small">{new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })}</div>
          <h1 style={{ marginTop: 4 }}>Hello, {user.role === "clinician" ? "Dr. " : ""}{first}</h1>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <label htmlFor="search" style={{ position: "absolute", left: -9999 }}>Search patients</label>
          <input id="search" placeholder="Search name or MRN" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 240 }} />
          <button className="primary" onClick={() => nav("/upload")}>Upload scans</button>
        </div>
      </div>
      <div className="stats">
        <Stat label="Waiting for review" value={sys?.counts?.needs_review ?? "-"} hint="documents read, not yet approved" />
        <Stat label="Critical alerts" value={crit} color={crit ? "#B3261E" : undefined} hint="allergy conflicts, critical labs" />
        <Stat label="Patients" value={patients.length} hint={`${sys?.counts?.documents ?? "-"} documents on file`} />
        <Stat label="Unmatched documents" value={unmatched.length} hint="link to a patient or create one" />
      </div>
      {unmatched.length > 0 && (
        <div className="card">
          <h2 style={{ marginBottom: 10 }}>Documents without a patient</h2>
          <div className="chips">
            {unmatched.slice(0, 8).map((d) => (
              <button key={d.id} className="chip" onClick={() => nav(`/documents/${d.id}`)}>{d.filename} · {d.doc_type.replaceAll("_", " ")}</button>
            ))}
          </div>
        </div>
      )}
      <section className="card flush" aria-label="Patients">
        <div className="card-head">
          <h2>Patients</h2>
          <div className="chips">
            <button className={"chip" + (filter === "alerts" ? " on" : "")} onClick={() => setFilter("alerts")}>With alerts</button>
            <button className={"chip" + (filter === "all" ? " on" : "")} onClick={() => setFilter("all")}>All</button>
          </div>
        </div>
        <div className="table-wrap">
          <table className="list" style={{ minWidth: 760 }}>
            <thead><tr><th>Patient</th><th>MRN</th><th>Most urgent alert</th><th>Alerts</th><th>Documents</th><th>Last activity</th></tr></thead>
            <tbody>
              {list.map((p) => (
                <tr key={p.id} className="click" onClick={() => nav(`/patients/${p.id}`)}>
                  <td><a href={`/patients/${p.id}`} onClick={(e) => e.preventDefault()} style={{ fontWeight: 500 }}>{p.full_name}</a>
                    <div className="tiny muted">{p.sex || ""}{p.dob ? ` · ${new Date().getFullYear() - Number(p.dob.slice(0, 4))} y` : ""}</div></td>
                  <td className="mono small">{p.mrn}</td>
                  <td>{p.top_alert ? <span className={`pill ${p.critical ? "crit" : p.major ? "warn" : "info"}`}>{p.critical ? "Critical" : p.major ? "Major" : "Note"} · {p.top_alert}</span> : <span className="muted">No alerts</span>}</td>
                  <td>{p.alerts}</td>
                  <td>{p.documents}</td>
                  <td className="muted">{ago(p.last_activity)}</td>
                </tr>
              ))}
              {list.length === 0 && <tr><td colSpan={6} className="muted">No patients match.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
