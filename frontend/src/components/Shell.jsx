import React, { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { ago, api } from "../api.js";
import { useUser } from "../App.jsx";

const MENUS = {
  clinician: [["/", "Patients"], ["/review", "Review queue", "review"], ["/upload", "Upload documents"], ["/claims", "Claims"]],
  admin: [["/", "Patients"], ["/review", "Review queue", "review"], ["/upload", "Upload documents"], ["/claims", "Claims"],
    ["/review/claims", "Claim decisions"], ["/admin", "Admin"]],
  insurance_reviewer: [["/review/claims", "Claims to review", "claims"]],
  patient: [["/me", "My record"], ["/claims", "My claims"]],
};
const ROLE = { clinician: "Clinician", admin: "Administrator", insurance_reviewer: "Insurance reviewer", patient: "Patient" };

function Bell() {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const nav = useNavigate();
  const load = () => api.get("/api/notifications").then(setItems).catch(() => {});
  useEffect(() => { load(); const t = setInterval(load, 15000); return () => clearInterval(t); }, []);
  const unread = items.filter((n) => !n.read).length;
  return (
    <div className="bell" style={{ position: "relative" }}>
      <button aria-label={`Notifications, ${unread} unread`} onClick={() => { setOpen(!open); if (!open && unread) api.post("/api/notifications/read").then(load); }}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10 21a2 2 0 0 0 4 0"/></svg>
      </button>
      {unread > 0 && <span className="n">{unread}</span>}
      {open && (
        <div className="popover">
          {items.length === 0 && <div className="item muted">No notifications yet.</div>}
          {items.map((n) => (
            <div key={n.id} className={"item" + (n.read ? "" : " unread")} style={{ cursor: n.link ? "pointer" : "default" }}
              onClick={() => { if (n.link) { setOpen(false); nav(n.link); } }}>
              <div style={{ fontWeight: 500 }}>{n.title}</div>
              {n.body && <div className="muted">{n.body}</div>}
              <div className="tiny muted">{ago(n.at)}</div>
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
    return () => clearInterval(t);
  }, []);
  const insurer = user.role === "insurance_reviewer";
  const counts = { review: sys?.counts?.needs_review, claims: sys?.counts?.claims_under_review };
  const ocr = sys?.ocr;
  return (
    <div className={"shell" + (insurer ? " theme-insurer" : "")}>
      <nav className="nav" aria-label="Main">
        <div className="brand"><span className="logo">M</span>{insurer ? "MediScan Claims" : "MediScan AI"}</div>
        {MENUS[user.role].map(([to, label, c]) => (
          <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
            {label}{c && counts[c] > 0 && <span className="count">{counts[c]}</span>}
          </NavLink>
        ))}
        <div className="foot">
          {ocr && user.role !== "patient" && (
            <div style={{ marginBottom: 10 }}>
              <div className="who"><span className="dot" style={{ background: ocr.unlimited_online ? "#3DD68C" : "#E8A33D" }} />
                {ocr.unlimited_online ? "Unlimited-OCR online" : "Tesseract (CPU)"}</div>
              <div style={{ color: "var(--nav-muted)" }}>
                {ocr.unlimited_online ? "GPU server connected" : "GPU server offline"}{ocr.cached_gpu_results ? ` · ${ocr.cached_gpu_results} cached GPU results` : ""}
              </div>
            </div>
          )}
          <div className="who">{user.full_name}</div>
          <div style={{ color: "var(--nav-muted)" }}>{ROLE[user.role]}</div>
          <button className="small" style={{ marginTop: 8, background: "transparent", color: "var(--nav-text)", borderColor: "rgba(255,255,255,.25)" }} onClick={logout}>Sign out</button>
        </div>
      </nav>
      <main className="main">
        <div style={{ position: "absolute", right: 24, top: 18 }}><Bell /></div>
        {children}
      </main>
    </div>
  );
}
