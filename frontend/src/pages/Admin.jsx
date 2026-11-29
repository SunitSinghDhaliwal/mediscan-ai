import React, { useEffect, useState } from "react";
import { ago, api } from "../api.js";
import { Loading, Stat } from "../components/bits.jsx";

const ROLES = ["clinician", "insurance_reviewer", "admin", "patient"];

export default function Admin() {
  const [sys, setSys] = useState(null);
  const [users, setUsers] = useState([]);
  const [log, setLog] = useState([]);
  const [patients, setPatients] = useState([]);
  const [form, setForm] = useState({ email: "", full_name: "", password: "", role: "clinician", patient_id: "" });
  const [msg, setMsg] = useState("");
  const load = () => {
    api.get("/api/system/status").then(setSys);
    api.get("/api/users").then(setUsers);
    api.get("/api/audit?limit=80").then(setLog);
    api.get("/api/patients?limit=200").then(setPatients);
  };
  useEffect(load, []);
  const add = async (e) => {
    e.preventDefault();
    if (!form.email || !form.full_name || form.password.length < 8) return setMsg("Fill every field; password needs 8+ characters.");
    try {
      await api.post("/api/users", { ...form, patient_id: form.role === "patient" ? Number(form.patient_id) || null : null });
      setMsg("User added.");
      setForm({ email: "", full_name: "", password: "", role: "clinician", patient_id: "" });
      load();
    } catch (x) { setMsg(x.message); }
  };
  const toggle = async (u) => { try { await api.patch(`/api/users/${u.id}`, { is_active: !u.is_active }); load(); } catch (x) { setMsg(x.message); } };
  if (!sys) return <Loading />;
  const o = sys.ocr;
  return (
    <>
      <div className="topbar" style={{ paddingRight: 60 }}><h1>Administration</h1></div>
      <div className="stats">
        <Stat label="OCR engine in use" value={o.active_engine === "unlimited" ? "Unlimited-OCR" : "Tesseract"} hint={o.unlimited_online ? `GPU server at ${o.unlimited_url}` : `GPU server offline (${o.unlimited_url})`} />
        <Stat label="Cached GPU results" value={o.cached_gpu_results} hint="earlier Unlimited-OCR runs, by file hash" />
        <Stat label="Documents" value={sys.counts.documents} hint={`${sys.counts.needs_review} waiting for review`} />
        <Stat label="Users" value={sys.counts.users} hint={`${sys.counts.patients} patients`} />
      </div>
      <div className="row">
        <section className="card flush grow">
          <div className="card-head"><h2>Users</h2></div>
          <div className="table-wrap">
            <table className="list">
              <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th></th></tr></thead>
              <tbody>{users.map((u) => (
                <tr key={u.id}>
                  <td>{u.full_name}</td><td className="small">{u.email}</td><td className="small">{u.role.replace("_", " ")}</td>
                  <td>{u.is_active ? <span className="pill ok">Active</span> : <span className="pill info">Disabled</span>}</td>
                  <td><button className="small" onClick={() => toggle(u)}>{u.is_active ? "Disable" : "Enable"}</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </section>
        <form className="card side" onSubmit={add} style={{ gap: 10 }}>
          <h2>Add user</h2>
          <label className="field">Full name<input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></label>
          <label className="field">Email<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
          <label className="field">Password<input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
          <label className="field">Role<select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>{ROLES.map((r) => <option key={r} value={r}>{r.replace("_", " ")}</option>)}</select></label>
          {form.role === "patient" && (
            <label className="field">Patient record<select value={form.patient_id} onChange={(e) => setForm({ ...form, patient_id: e.target.value })}>
              <option value="">Choose...</option>{patients.map((p) => <option key={p.id} value={p.id}>{p.full_name} · {p.mrn}</option>)}</select></label>
          )}
          {msg && <div className="small">{msg}</div>}
          <button className="primary">Add user</button>
        </form>
      </div>
      <section className="card flush">
        <div className="card-head"><h2>Audit log</h2><span className="muted small">every login, view, upload, edit and decision</span></div>
        <div className="table-wrap">
          <table className="list">
            <thead><tr><th>When</th><th>User</th><th>Action</th><th>On</th><th>Detail</th></tr></thead>
            <tbody>{log.map((a) => (
              <tr key={a.id}><td className="small muted">{ago(a.at)}</td><td>{a.user}</td><td className="mono small">{a.action}</td>
                <td className="small">{a.entity ? `${a.entity} #${a.entity_id}` : "-"}</td><td className="tiny muted">{a.detail ? JSON.stringify(a.detail) : ""}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </section>
    </>
  );
}
