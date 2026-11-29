import React, { useState } from "react";
import { api } from "../api.js";

const DEMO = [
  ["doctor@mediscan.local", "Clinician"],
  ["reviewer@mediscan.local", "Insurance reviewer"],
  ["simran@patient.local", "Patient"],
  ["admin@mediscan.local", "Admin"],
];

export default function Login({ onLogin }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e, em = email, pw = password) => {
    e && e.preventDefault();
    if (!em || !pw) return setErr("Enter your email and password.");
    setBusy(true);
    setErr("");
    try {
      await api.login(em, pw);
      onLogin();
    } catch (x) {
      setErr(x.message || "Couldn't sign in.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="login">
      <div className="box">
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 18 }}>
          <span style={{ width: 36, height: 36, borderRadius: 9, background: "#0E5E57", color: "#fff", display: "grid", placeItems: "center", fontWeight: 600 }}>M</span>
          <div>
            <div style={{ fontWeight: 600, fontSize: 20 }}>MediScan AI</div>
            <div className="muted small">EMR extraction, clinical alerts and claim assistance</div>
          </div>
        </div>
        <form className="card" onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <label className="field">Email<input type="email" value={email} onChange={(e) => { setEmail(e.target.value); setErr(""); }} autoComplete="username" placeholder="doctor@mediscan.local" /></label>
          <label className="field">Password<input type="password" value={password} onChange={(e) => { setPassword(e.target.value); setErr(""); }} autoComplete="current-password" /></label>
          {err && <div className="error" role="alert">{err}</div>}
          <button className="primary" disabled={busy}>{busy ? "Signing in..." : "Sign in"}</button>
        </form>
        <div className="card" style={{ marginTop: 14 }}>
          <div className="small muted" style={{ marginBottom: 8 }}>Demo accounts (password mediscan123)</div>
          <div className="chips">
            {DEMO.map(([e, label]) => (
              <button key={e} type="button" className="chip" onClick={() => { setEmail(e); setPassword("mediscan123"); submit(null, e, "mediscan123"); }}>{label}</button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
