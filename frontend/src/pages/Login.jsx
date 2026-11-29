import React, { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Logo } from "../components/bits.jsx";

const DEMO = [
  ["doctor@mediscan.local", "Doctor", "Dr. Navneet Kaur, OPD"],
  ["reviewer@mediscan.local", "Insurance reviewer", "Rohit Bansal, TPA desk"],
  ["patient@mediscan.local", "Patient", "Has a claim waiting on a paper"],
  ["admin@mediscan.local", "Admin", "Users, audit log, OCR"],
];

export default function Login({ onLogin }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const submit = async (e, em = email, pw = password) => {
    e && e.preventDefault();
    if (!em || !pw) return setErr("Enter your email and password.");
    setBusy(em);
    setErr("");
    try {
      await api.login(em, pw);
      onLogin();
    } catch (x) {
      setErr(x.status === 401 ? "That email and password don't match an account." : x.message || "Couldn't sign in.");
    } finally {
      setBusy("");
    }
  };
  return (
    <div className="login">
      <div className="side">
        <Link to="/" className="brand" style={{ padding: 0, fontSize: 20 }}><Logo />MediScan</Link>
        <div style={{ marginTop: "auto" }}>
          <h1 style={{ color: "#fff", maxWidth: "11em" }}>Paper in. A record you can trust out.</h1>
          <p style={{ color: "var(--green-soft)", fontSize: 17, marginTop: 18, maxWidth: "30em" }}>Every value MediScan reads is shown next to the scan it came from, and nothing reaches a patient record or an insurer until a person signs it off.</p>
        </div>
        <div className="paper" style={{ marginTop: 44, width: 300, padding: "18px 22px", transform: "rotate(-3deg)", color: "#3A403E", fontSize: 13, lineHeight: "30px" }}>
          <div style={{ fontWeight: 800, color: "var(--text)" }}>Prescription</div>
          <div>&#8478; <span className="hand" style={{ fontSize: 19 }}>Tab Telma 40 1-0-0</span></div>
          <div><span className="hand" style={{ fontSize: 19 }}>Tab Glycomet GP 1 1-0-1</span></div>
        </div>
      </div>
      <div className="form-side">
        <div>
          <h2 style={{ fontSize: 32, letterSpacing: "-.03em" }}>Sign in</h2>
          <p className="muted" style={{ marginTop: 6 }}>Use a demo account below, or your own login.</p>
        </div>
        <form onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <label className="field">Email<input type="email" value={email} onChange={(e) => { setEmail(e.target.value); setErr(""); }} autoComplete="username" /></label>
          <label className="field">Password<input type="password" value={password} onChange={(e) => { setPassword(e.target.value); setErr(""); }} autoComplete="current-password" /></label>
          {err && <div className="error" role="alert">{err}</div>}
          <button className="primary" style={{ height: 48 }} disabled={!!busy}>{busy && busy === email ? "Signing in" : "Sign in"}</button>
        </form>
        <div>
          <div style={{ fontWeight: 700, marginBottom: 10 }}>Demo accounts</div>
          <div className="role-pick">
            {DEMO.map(([e, label, who]) => (
              <button key={e} type="button" disabled={!!busy} onClick={() => { setEmail(e); setPassword("mediscan123"); submit(null, e, "mediscan123"); }}>
                {busy === e ? "Signing in" : label}<span>{who}</span>
              </button>
            ))}
          </div>
          <p className="muted small" style={{ marginTop: 10 }}>All demo accounts use the password mediscan123.</p>
        </div>
      </div>
    </div>
  );
}
