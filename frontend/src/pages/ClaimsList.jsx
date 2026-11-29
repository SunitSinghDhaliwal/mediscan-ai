import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, fmtDate, inr } from "../api.js";
import { useUser } from "../App.jsx";
import { Loading, scoreColor, StatusPill } from "../components/bits.jsx";

export default function ClaimsList() {
  const { user } = useUser();
  const nav = useNavigate();
  const [claims, setClaims] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/api/claims").then(setClaims); }, []);
  const start = async () => {
    try { const c = await api.post("/api/claims", {}); nav(`/claims/${c.id}`); } catch (e) { setErr(e.message); }
  };
  if (!claims) return <Loading />;
  const patient = user.role === "patient";
  return (
    <>
      <div className="topbar" style={{ paddingRight: 60 }}>
        <div>
          <h1>{patient ? "My insurance claims" : "Insurance claims"}</h1>
          <div className="muted small" style={{ marginTop: 4 }}>
            {patient ? "Upload your hospital papers; we check them before they reach the insurer." : "Claims opened by patients or the hospital desk. Start one from a patient's record."}
          </div>
        </div>
        {patient && <button className="primary" onClick={start}>Start a claim</button>}
      </div>
      {err && <div className="error">{err}</div>}
      <section className="card flush">
        <div className="table-wrap">
          <table className="list" style={{ minWidth: 720 }}>
            <thead><tr><th>Claim</th>{!patient && <th>Patient</th>}<th>Treatment</th><th>Status</th><th>Score</th><th>Claimed</th><th>Opened</th></tr></thead>
            <tbody>
              {claims.map((c) => (
                <tr key={c.id} className="click" onClick={() => nav(`/claims/${c.id}`)}>
                  <td className="mono small" style={{ color: "var(--accent)" }}>{c.claim_no}</td>
                  {!patient && <td>{c.patient_name}</td>}
                  <td>{c.title || <span className="muted">-</span>}</td>
                  <td><StatusPill status={c.status} /></td>
                  <td style={{ color: scoreColor(c.score), fontWeight: 600 }}>{c.score ?? "-"}</td>
                  <td>{inr(c.claimed_amount)}</td>
                  <td className="muted small">{fmtDate(c.created_at)}</td>
                </tr>
              ))}
              {claims.length === 0 && <tr><td colSpan={7} className="muted">No claims yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
