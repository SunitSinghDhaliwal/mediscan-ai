import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, fmtDate, inr, liveEvents } from "../api.js";
import { useUser } from "../App.jsx";
import { Loading, StatusPill } from "../components/bits.jsx";

export default function ClaimsList() {
  const { user } = useUser();
  const nav = useNavigate();
  const [claims, setClaims] = useState(null);
  const [patients, setPatients] = useState([]);
  const [pid, setPid] = useState("");
  const [err, setErr] = useState("");
  const load = () => api.get("/api/claims").then(setClaims);
  useEffect(() => {
    load();
    if (user.role !== "patient") api.get("/api/patients?limit=200").then(setPatients).catch(() => {});
    return liveEvents((e) => e.type === "claim" && load());
  }, []);
  const create = async () => {
    setErr("");
    try {
      const c = await api.post("/api/claims", user.role === "patient" ? {} : { patient_id: Number(pid) });
      nav(`/claims/${c.id}`);
    } catch (e) { setErr(e.message); }
  };
  if (!claims) return <Loading />;
  return (
    <>
      <div className="head">
        <div><h1>Insurance claims</h1><p className="lede">Put together the papers for a hospital stay. MediScan checks them against the policy before the insurer sees them.</p></div>
        <div className="row">
          {user.role !== "patient" && (
            <label><span className="sr">Patient</span>
              <select value={pid} onChange={(e) => setPid(e.target.value)} style={{ width: 240 }}>
                <option value="">Choose a patient</option>
                {patients.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
              </select></label>
          )}
          <button className="primary" onClick={create} disabled={user.role !== "patient" && !pid}>Start a claim</button>
        </div>
      </div>
      {err && <div className="notice crit">{err}</div>}
      <div className="table-wrap">
        <table className="list" style={{ minWidth: 820 }}>
          <thead><tr><th>Claim</th><th>Patient</th><th>Where it is</th><th style={{ textAlign: "right" }}>Claimed</th><th style={{ textAlign: "right" }}>Payable</th><th>Updated</th></tr></thead>
          <tbody>
            {claims.map((c) => (
              <tr key={c.id} className="click" onClick={() => nav(`/claims/${c.id}`)}>
                <td><Link to={`/claims/${c.id}`} onClick={(e) => e.stopPropagation()} style={{ fontWeight: 700, textDecoration: "none" }}>{c.claim_no}</Link>
                  <div className="tiny muted">{c.title || "Not checked yet"}</div></td>
                <td>{c.patient_name}</td>
                <td><StatusPill status={c.status} claim />{c.state_reason && c.status === "incomplete" && <div className="tiny muted" style={{ marginTop: 4, maxWidth: 260 }}>{c.state_reason}</div>}</td>
                <td style={{ textAlign: "right" }}>{c.claimed_amount != null ? inr(c.claimed_amount) : "-"}</td>
                <td style={{ textAlign: "right", fontWeight: 600 }}>{c.approved_amount != null ? inr(c.approved_amount) : c.admissible_amount != null ? inr(c.admissible_amount) : "-"}</td>
                <td className="muted small">{fmtDate(c.decided_at || c.submitted_at || c.created_at)}</td>
              </tr>
            ))}
            {claims.length === 0 && <tr><td colSpan={6} className="muted" style={{ padding: "28px 0" }}>No claims yet. Start one for a patient after a hospital stay.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}
