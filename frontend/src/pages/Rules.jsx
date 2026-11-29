import React, { useEffect, useState } from "react";
import { api, inr } from "../api.js";
import { Loading } from "../components/bits.jsx";

export default function Rules() {
  const [r, setR] = useState(null);
  useEffect(() => { api.get("/api/system/rules").then(setR); }, []);
  if (!r) return <Loading />;
  return (
    <>
      <div className="head">
        <div>
          <h1>Policy rules</h1>
          <p className="lede">Every claim is checked against these rules. They follow IRDAI's Master Circular on health insurance products (29 May 2024) and its list of non-payable items. Room caps and co-pay come from each plan's wording.</p>
        </div>
      </div>
      <div className="grid-2 even">
        <section className="panel">
          <h2>Waiting periods</h2>
          <div className="ruled">
            <div><span>Any illness in the first days of a new policy</span><b>{r.initial_waiting_days} days</b></div>
            <div><span>Conditions the insured had before buying the policy</span><b>{r.ped_waiting_months} months</b></div>
            {r.specific_waiting.map((w) => <div key={w.icd_prefix}><span>{w.condition} <span className="muted small">ICD {w.icd_prefix}</span></span><b>{w.months} months</b></div>)}
          </div>
          <p className="muted small" style={{ marginTop: 12 }}>IRDAI caps every waiting period at 36 months. Accidents are covered from day one.</p>
        </section>
        <section className="panel">
          <h2>Never covered</h2>
          <div className="ruled">
            {r.exclusions.map((e) => <div key={e.icd_prefix}><span>{e.reason}</span><span className="muted small">ICD {e.icd_prefix}</span></div>)}
          </div>
          <h2 style={{ marginTop: 28 }}>Papers a claim needs</h2>
          <div className="ruled">{r.required_docs.map((d) => <div key={d.type}><span>{d.label}</span></div>)}</div>
        </section>
      </div>
      <section className="panel">
        <h2>Plans in the demo</h2>
        <div className="table-wrap">
          <table className="list" style={{ marginTop: 14, minWidth: 720 }}>
            <thead><tr><th>Plan</th><th style={{ textAlign: "right" }}>Sum insured</th><th>Room limit</th><th style={{ textAlign: "right" }}>Room cap a day</th><th style={{ textAlign: "right" }}>Co-pay</th></tr></thead>
            <tbody>{r.plans.map((p) => (
              <tr key={p.product}><td><b style={{ fontWeight: 600 }}>{p.insurer}</b> <span className="muted">{p.product}</span></td>
                <td style={{ textAlign: "right" }}>{inr(p.sum_insured)}</td><td>{p.room_rent}</td>
                <td style={{ textAlign: "right" }}>{p.room_cap ? inr(p.room_cap) : "No cap"}</td><td style={{ textAlign: "right" }}>{p.copay_pct ? `${p.copay_pct}%` : "None"}</td></tr>
            ))}</tbody>
          </table>
        </div>
        <p className="muted small" style={{ marginTop: 14 }}>When the room costs more than the cap, charges tied to the room (nursing, doctor visits, OT) are paid in the same proportion. Medicines and implants are paid in full.</p>
      </section>
      <section className="panel tint">
        <h2>Items that are never payable</h2>
        <p className="muted" style={{ marginTop: 6 }}>From IRDAI's list of non-medical items. Matched against each line of the hospital bill.</p>
        <div className="row" style={{ marginTop: 14, gap: 8 }}>{r.non_payable.map((n) => <span key={n} className="pill info" style={{ background: "#fff" }}>{n}</span>)}</div>
      </section>
    </>
  );
}
