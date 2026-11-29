import React, { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ago, api, liveEvents } from "../api.js";
import { Avatar, Loading } from "../components/bits.jsx";

export default function Patients() {
  const nav = useNavigate();
  const [patients, setPatients] = useState(null);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const load = () => api.get("/api/patients/overview").then(setPatients);
  useEffect(() => { load(); return liveEvents(() => load()); }, []);
  const list = useMemo(() => {
    if (!patients) return [];
    let l = [...patients].sort((a, b) => b.critical - a.critical || b.major - a.major || a.full_name.localeCompare(b.full_name));
    if (filter === "alerts") l = l.filter((p) => p.critical + p.major > 0);
    const n = q.trim().toLowerCase();
    if (n) l = l.filter((p) => p.full_name.toLowerCase().includes(n) || p.mrn.toLowerCase().includes(n));
    return l;
  }, [patients, q, filter]);
  if (!patients) return <Loading />;
  return (
    <>
      <div className="head">
        <div><h1>Patients</h1><p className="lede">{patients.length} patients. Records are built from papers you've signed off.</p></div>
        <Link className="btn primary" to="/upload">Upload papers</Link>
      </div>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div className="seg" role="tablist">
          <button role="tab" aria-selected={filter === "all"} className={filter === "all" ? "on" : ""} onClick={() => setFilter("all")}>Everyone</button>
          <button role="tab" aria-selected={filter === "alerts"} className={filter === "alerts" ? "on" : ""} onClick={() => setFilter("alerts")}>With alerts</button>
        </div>
        <label style={{ width: 300, maxWidth: "100%" }}><span className="sr">Search patients</span>
          <input placeholder="Search by name or MRN" value={q} onChange={(e) => setQ(e.target.value)} /></label>
      </div>
      <div className="table-wrap">
        <table className="list" style={{ minWidth: 760 }}>
          <thead><tr><th>Patient</th><th>Most urgent</th><th>Papers</th><th>Last paper</th></tr></thead>
          <tbody>
            {list.map((p) => (
              <tr key={p.id} className="click" onClick={() => nav(`/patients/${p.id}`)}>
                <td>
                  <div className="row" style={{ gap: 12, flexWrap: "nowrap" }}>
                    <Avatar name={p.full_name} size={38} tone={p.critical ? "red" : "green"} />
                    <div><Link to={`/patients/${p.id}`} style={{ fontWeight: 700, textDecoration: "none" }} onClick={(e) => e.stopPropagation()}>{p.full_name}</Link>
                      <div className="tiny muted">{[p.sex, p.dob && `${new Date().getFullYear() - Number(p.dob.slice(0, 4))} years`].filter(Boolean).join(", ")}</div></div>
                  </div>
                </td>
                <td>{p.top_alert ? <span style={{ color: p.critical ? "var(--red)" : p.major ? "var(--amber)" : "var(--muted)", fontWeight: p.critical ? 700 : 500 }}>{p.top_alert}</span>
                  : <span className="muted">Nothing flagged</span>}</td>
                <td>{p.documents}</td>
                <td className="muted">{ago(p.last_activity)}</td>
              </tr>
            ))}
            {list.length === 0 && <tr><td colSpan={4} className="muted">No patients match "{q}".</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}
