import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, fmtDate, inr, liveEvents } from "../api.js";
import { useUser } from "../App.jsx";
import { Loading } from "../components/bits.jsx";
import { RecordView } from "./Patient.jsx";

const STEPS = [["draft", "Papers sent"], ["checked", "Read and checked"], ["insurer", "Insurer decides"], ["done", "Money in your account"]];

function where(c) {
  if (c.status === "draft") return 0;
  if (c.status === "incomplete" || c.status === "docs_requested") return 1;
  if (c.status === "under_review") return 2;
  return 3;
}
const HEADLINE = {
  draft: "Add the papers from your stay.", incomplete: "Some papers are missing.", docs_requested: "The insurer needs one more paper.",
  under_review: "With the insurer now.", approved: "Approved.", rejected: "Not approved.",
};

function ClaimCard({ c }) {
  const nav = useNavigate();
  const act = ["draft", "incomplete", "docs_requested"].includes(c.status);
  const step = where(c);
  return (
    <section className={`panel ${act ? "green" : ""}`}>
      <div className="small" style={{ color: act ? "var(--green-soft)" : "var(--muted)" }}>{c.title || "New claim"}, {c.claim_no}</div>
      <h2 style={{ fontSize: 28, letterSpacing: "-.03em", marginTop: 4 }}>{HEADLINE[c.status]}</h2>
      {c.state_reason && act && <p style={{ marginTop: 8, color: "var(--green-soft)" }}>{c.state_reason}</p>}
      {act && <button className="light block" style={{ marginTop: 18, height: 50 }} onClick={() => nav(`/claims/${c.id}`)}>{c.status === "draft" ? "Add papers" : "Add the missing paper"}</button>}
      {(c.admissible_amount != null || c.approved_amount != null) && (
        <div style={{ marginTop: 22 }}>
          <div className={act ? "" : "muted"} style={act ? { color: "var(--green-soft)" } : undefined}>{c.status === "approved" ? "Approved" : "Expected payout"}</div>
          <div style={{ fontSize: 40, fontWeight: 800, letterSpacing: "-.04em", lineHeight: 1.05 }}>{inr(c.approved_amount ?? c.admissible_amount)}</div>
          {c.claimed_amount != null && <div className="small" style={{ color: act ? "var(--green-soft)" : "var(--muted)" }}>of {inr(c.claimed_amount)} claimed</div>}
        </div>
      )}
      {c.status !== "rejected" && (
        <div className="steps" style={act ? { borderColor: "rgba(255,255,255,.5)" } : undefined}>
          {STEPS.map(([k, l], i) => (
            <div key={k} className={i < step || (i === 3 && c.status === "approved") ? "done" : i === step ? "now" : "later"}
              style={act ? { borderColor: "rgba(255,255,255,.16)", color: i === step ? "#fff" : i < step ? "#DCEBE5" : "rgba(255,255,255,.55)" } : undefined}>
              <span>{i === step && c.status !== "approved" ? (step === 1 ? "Waiting for your papers" : l) : l}</span>
              <span>{i < step || c.status === "approved" ? "Done" : i === step ? "Now" : ""}</span>
            </div>
          ))}
        </div>
      )}
      <div className="row" style={{ marginTop: 16, justifyContent: "space-between" }}>
        <span className="small" style={{ color: act ? "var(--green-soft)" : "var(--muted)" }}>Updated {fmtDate(c.decided_at || c.submitted_at || c.created_at)}</span>
        <Link className="link small" style={act ? { color: "#fff" } : undefined} to={`/claims/${c.id}`}>Details</Link>
      </div>
    </section>
  );
}

export default function MyClaims() {
  const { user } = useUser();
  const nav = useNavigate();
  const [claims, setClaims] = useState(null);
  const [err, setErr] = useState("");
  const load = () => api.get("/api/claims").then(setClaims).catch((e) => setErr(e.message));
  useEffect(() => { load(); return liveEvents((e) => e.type === "claim" && load()); }, []);
  if (!claims) return err ? <div className="notice crit">{err}</div> : <Loading />;
  const order = { docs_requested: 0, incomplete: 1, draft: 2, under_review: 3, approved: 4, rejected: 5 };
  const list = [...claims].sort((a, b) => order[a.status] - order[b.status]);
  const todo = list.filter((c) => ["draft", "incomplete", "docs_requested"].includes(c.status)).length;
  const start = async () => {
    try { const c = await api.post("/api/claims", {}); nav(`/claims/${c.id}`); } catch (e) { setErr(e.message); }
  };
  return (
    <>
      <div className="head">
        <div>
          <div className="kicker">Hello, {user.full_name.split(" ")[0]}</div>
          <h1>{todo ? `${todo === 1 ? "One claim needs" : `${todo} claims need`} something from you.` : list.length ? "Nothing needed from you." : "No claims yet."}</h1>
        </div>
        <button className="primary" onClick={start}>Start a new claim</button>
      </div>
      {err && <div className="notice crit">{err}</div>}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(min(100%, 380px), 1fr))", gap: 24, alignItems: "start" }}>
        {list.map((c) => <ClaimCard key={c.id} c={c} />)}
      </div>
      {list.length === 0 && <p className="muted">After a hospital stay, start a claim and photograph the bills and discharge papers. MediScan checks them before they go to your insurer.</p>}
    </>
  );
}

export function MyRecord() {
  const [rec, setRec] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/api/patients/me").then(setRec).catch((e) => setErr(e.message)); }, []);
  if (err) return <div className="notice warn">{err}</div>;
  if (!rec) return <Loading />;
  return <RecordView rec={rec} docLink={(d) => `/me/documents/${d}`} />;
}
