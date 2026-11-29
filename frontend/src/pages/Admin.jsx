import React, { useEffect, useState } from "react";
import { ago, api } from "../api.js";
import { Loading } from "../components/bits.jsx";

const ROLES = [["clinician", "Clinician"], ["insurance_reviewer", "Insurance reviewer"], ["admin", "Administrator"], ["patient", "Patient"]];
const ROLE = Object.fromEntries(ROLES);
const ACTION = (a) => a.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());

export default function Admin() {
  const [sys, setSys] = useState(null);
  const [users, setUsers] = useState([]);
  const [log, setLog] = useState([]);
  const [patients, setPatients] = useState([]);
  const [form, setForm] = useState({ email: "", full_name: "", password: "", role: "clinician", patient_id: "" });
  const [msg, setMsg] = useState(null);
  const load = () => {
    api.get("/api/system/status").then(setSys);
    api.get("/api/users").then(setUsers);
    api.get("/api/audit?limit=80").then(setLog);
    api.get("/api/patients?limit=200").then(setPatients);
  };
  useEffect(load, []);
  const add = async (e) => {
    e.preventDefault();
    if (!form.email || !form.full_name || form.password.length < 8) return setMsg(["crit", "Fill in every field. The password needs at least 8 characters."]);
    if (form.role === "patient" && !form.patient_id) return setMsg(["crit", "Pick which patient record this login is for."]);
    try {
      await api.post("/api/users", { ...form, patient_id: form.role === "patient" ? Number(form.patient_id) : null });
      setMsg(["ok", `Added ${form.full_name}.`]);
      setForm({ email: "", full_name: "", password: "", role: "clinician", patient_id: "" });
      load();
    } catch (x) { setMsg(["crit", x.message]); }
  };
  const toggle = async (u) => { try { await api.patch(`/api/users/${u.id}`, { is_active: !u.is_active }); load(); } catch (x) { setMsg(["crit", x.message]); } };
  if (!sys) return <Loading />;
  const o = sys.ocr;
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  return (
    <>
      <div className="head"><div><h1>Admin</h1><p className="lede">Who can sign in, which OCR engine is reading, and everything people have done.</p></div></div>

      <div className="grid-2 even">
        <section className={`panel ${o.unlimited_online ? "green" : "dark"}`}>
          <div className="muted">Reading engine</div>
          <h2 style={{ fontSize: 30, letterSpacing: "-.03em", marginTop: 4 }}>{o.unlimited_online ? "Unlimited-OCR on GPU" : "Tesseract on this machine"}</h2>
          <p style={{ marginTop: 8, color: o.unlimited_online ? "var(--green-soft)" : "#B5BBB8" }}>
            {o.unlimited_online ? `Connected to ${o.unlimited_url}.` : `The GPU server at ${o.unlimited_url || "the configured address"} isn't answering, so papers are read with Tesseract.`}
            {o.cached_gpu_results ? ` ${o.cached_gpu_results} earlier GPU reads are saved and reused when the same scan comes in.` : ""}
          </p>
        </section>
        <section className="panel">
          <h2>In the system</h2>
          <div className="ruled">
            <div><span>Patients</span><b>{sys.counts.patients}</b></div>
            <div><span>Papers</span><b>{sys.counts.documents}</b></div>
            <div><span>Papers waiting to be checked</span><b>{sys.counts.needs_review}</b></div>
            <div><span>Claims with the insurer</span><b>{sys.counts.claims_under_review}</b></div>
          </div>
        </section>
      </div>

      <div className="grid-2">
        <section>
          <h2>People who can sign in</h2>
          <div className="table-wrap">
            <table className="list" style={{ marginTop: 12 }}>
              <thead><tr><th>Name</th><th>Role</th><th /></tr></thead>
              <tbody>{users.map((u) => (
                <tr key={u.id} style={{ opacity: u.is_active ? 1 : 0.5 }}>
                  <td><b style={{ fontWeight: 600 }}>{u.full_name}</b><div className="tiny muted">{u.email}</div></td>
                  <td>{ROLE[u.role] || u.role}{!u.is_active && <span className="pill info" style={{ marginLeft: 8 }}>Turned off</span>}</td>
                  <td style={{ textAlign: "right" }}><button className="small" onClick={() => toggle(u)}>{u.is_active ? "Turn off" : "Turn on"}</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </section>
        <section className="panel tint">
          <h2>Add someone</h2>
          <form onSubmit={add} className="stack tight" style={{ marginTop: 14 }}>
            <label className="field">Full name<input value={form.full_name} onChange={set("full_name")} /></label>
            <label className="field">Email<input type="email" value={form.email} onChange={set("email")} /></label>
            <label className="field">Password<input type="password" value={form.password} onChange={set("password")} autoComplete="new-password" /></label>
            <label className="field">Role<select value={form.role} onChange={set("role")}>{ROLES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
            {form.role === "patient" && (
              <label className="field">Patient record<select value={form.patient_id} onChange={set("patient_id")}>
                <option value="">Choose</option>{patients.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}</select></label>
            )}
            {msg && <div className={`notice ${msg[0]}`} role="status">{msg[1]}</div>}
            <button className="primary">Add person</button>
          </form>
        </section>
      </div>

      <section>
        <div className="panel-head"><h2>Audit log</h2><span className="muted small">Every sign-in, view, upload, edit and decision</span></div>
        <div className="table-wrap">
          <table className="list" style={{ marginTop: 12, minWidth: 760 }}>
            <thead><tr><th>When</th><th>Who</th><th>What</th><th>On</th></tr></thead>
            <tbody>{log.map((a) => (
              <tr key={a.id}><td className="small muted" style={{ whiteSpace: "nowrap" }}>{ago(a.at)}</td><td>{a.user}</td><td>{ACTION(a.action)}</td>
                <td className="small muted">{a.entity ? `${a.entity.replaceAll("_", " ")} ${a.entity_id}` : "-"}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </section>
    </>
  );
}
