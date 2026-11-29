import React, { useEffect, useRef, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { ago, api, liveEvents } from "../api.js";
import { useUser } from "../App.jsx";
import { Logo } from "./bits.jsx";

const MENUS = {
  clinician: [["/", "Today"], ["/patients", "Patients"], ["/review", "Papers to check", "review"], ["/upload", "Upload"], ["/claims", "Claims"]],
  admin: [["/", "Today"], ["/patients", "Patients"], ["/review", "Papers to check", "review"], ["/upload", "Upload"], ["/claims", "Claims"],
    ["/review/claims", "Claim decisions", "claims"], ["/admin", "Admin"]],
  insurance_reviewer: [["/review/claims", "Claims to decide", "claims"], ["/review/decided", "Decided"], ["/rules", "Policy rules"]],
  patient: [["/me", "My claims"], ["/me/record", "My record"]],
};
const ROLE = { clinician: "Clinician", admin: "Administrator", insurance_reviewer: "Insurance reviewer, TPA desk", patient: "Patient" };

function Bell() {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const nav = useNavigate();
  const ref = useRef(null);
  const load = () => api.get("/api/notifications").then(setItems).catch(() => {});
  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    const off = liveEvents((e) => e.type === "notification" && load());
    return () => { clearInterval(t); off(); };
  }, []);
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false);
    const esc = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open]);
  const unread = items.filter((n) => !n.read).length;
  return (
    <div ref={ref} style={{ position: "relative" }}>
      <button className="icon-btn" aria-label={`Notifications, ${unread} unread`} aria-expanded={open}
        onClick={() => { setOpen(!open); if (!open && unread) api.post("/api/notifications/read").then(load); }}>
        <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" aria-hidden="true"><path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9" /><path d="M10 20a2 2 0 0 0 4 0" /></svg>
        {unread > 0 && <span className="badge">{unread}</span>}
      </button>
      {open && (
        <div className="popover" role="dialog" aria-label="Notifications">
          <div style={{ padding: "8px 14px 10px", fontWeight: 800, fontSize: 17 }}>Notifications</div>
          {items.length === 0 && <div className="item muted" style={{ cursor: "default" }}>Nothing yet. You'll see claim updates and finished scans here.</div>}
          {items.map((n) => (
            <div key={n.id} className={"item" + (n.read ? "" : " unread")} onClick={() => { if (n.link) { setOpen(false); nav(n.link); } }}>
              <div style={{ fontWeight: 600 }}>{n.title}</div>
              {n.body && <div className="muted small" style={{ marginTop: 2 }}>{n.body}</div>}
              <div className="tiny muted" style={{ marginTop: 4 }}>{ago(n.at)}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Shell({ children }) {
  const { user, logout } = useUser();
  const [sys, setSys] = useState(null);
  useEffect(() => {
    const load = () => api.get("/api/system/status").then(setSys).catch(() => {});
    load();
    const t = setInterval(load, 20000);
    const off = liveEvents(() => load());
    return () => { clearInterval(t); off(); };
  }, []);
  const counts = { review: sys?.counts?.needs_review, claims: sys?.counts?.claims_under_review };
  const ocr = sys?.ocr;
  const ocrLine = !ocr ? null : ocr.unlimited_online ? ["var(--ok-bright)", "Reading with Unlimited-OCR on GPU"]
    : ocr.cached_gpu_results ? ["#FFC870", `Tesseract, plus ${ocr.cached_gpu_results} saved GPU reads`] : ["#FFC870", "Reading with Tesseract (GPU offline)"];
  return (
    <div className="shell">
      <aside className="rail">
        <Link to="/" className="brand"><Logo />MediScan</Link>
        <nav aria-label="Main">
          {MENUS[user.role].map(([to, label, c]) => (
            <NavLink key={to} to={to} end className={({ isActive }) => (isActive ? "active" : "")}>
              <span>{label}</span>{c && counts[c] > 0 && <span className="count">{counts[c]}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="foot">
          {ocrLine && user.role !== "patient" && <div><span className="dot" style={{ background: ocrLine[0] }} />{ocrLine[1]}</div>}
          <div className="who">{user.full_name}</div>
          <div>{ROLE[user.role]}</div>
          <button className="signout" onClick={logout}>Sign out</button>
        </div>
      </aside>
      <div className="main">
        <div className="topline"><Bell /></div>
        <main className="content">{children}</main>
      </div>
    </div>
  );
}
