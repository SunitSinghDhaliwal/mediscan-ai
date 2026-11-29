import React from "react";
import { Link } from "react-router-dom";
import { Logo } from "../components/bits.jsx";

const Ring = ({ w = 200, h = 44, style }) => (
  <svg style={{ position: "absolute", overflow: "visible", ...style }} width={w} height={h} viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true">
    <path d="M4 17C5 6 40 2 70 3c22 1 28 6 27 13-1 10-40 12-65 10C10 25 1 21 5 11" fill="none" stroke="#D3261C" strokeWidth="2.4" vectorEffect="non-scaling-stroke" strokeLinecap="round" />
  </svg>
);

const READS = [
  ["Blood pressure", "130/8o", "130/80", "The letter o read as zero"],
  ["Diagnosis code", "121.4", "I21.4", "ICD-10 codes start with a letter"],
  ["Medicine", "Glycomel GP1", "Glycomet GP 1", "Matched to the drug list"],
  ["Phone", "98140 2271", null, "Only 9 digits, so a person checks it"],
];

export default function Landing() {
  return (
    <div className="pub">
      <header className="pub-nav">
        <Link to="/" className="brand" style={{ padding: 0, fontSize: 21 }}><Logo size={26} />MediScan</Link>
        <nav aria-label="Sections">
          <a href="#how">How it reads</a><a href="#who">Who it's for</a><a href="#tested">How we tested it</a>
        </nav>
        <div style={{ marginLeft: "auto", display: "flex", gap: 10 }}>
          <Link className="btn small" to="/login">Sign in</Link>
          <Link className="btn small primary" to="/login">Try the demo</Link>
        </div>
      </header>

      <section className="hero">
        <div>
          <h1>Handwritten forms, read and checked.</h1>
          <p className="lede">MediScan reads encounter forms, prescriptions, lab reports and hospital bills. It builds the patient record, flags clashes a doctor should see, and checks insurance claims against the policy before anyone signs.</p>
          <div className="row" style={{ marginTop: 36, gap: 12 }}>
            <Link className="btn primary" to="/login" style={{ height: 48, padding: "0 24px" }}>Try the demo</Link>
            <a className="btn" href="#how" style={{ height: 48, padding: "0 24px" }}>See how it reads a form</a>
          </div>
        </div>

        <div style={{ position: "relative", height: 600 }} aria-label="A scanned form being turned into a patient record">
          <div className="paper" style={{ position: "absolute", left: 10, top: 20, width: "min(430px, 78%)", height: 540, transform: "rotate(-4deg)", padding: "30px 32px", fontSize: 13, color: "#3A403E", lineHeight: "32px" }}>
            <div style={{ fontWeight: 800, fontSize: 15, color: "var(--text)", borderBottom: "2px solid var(--text)", paddingBottom: 6, marginBottom: 8 }}>Adult encounter form</div>
            <div>Name <span className="hand box-draw" style={{ fontSize: 20, marginLeft: 6 }}>Simran Sharma</span></div>
            <div>Age <span className="hand box-draw draw-2" style={{ fontSize: 20, marginLeft: 6 }}>71</span> &nbsp; Sex <span className="hand" style={{ fontSize: 20 }}>F</span></div>
            <div>BP <span className="hand box-draw draw-3" style={{ fontSize: 20, marginLeft: 6 }}>138/84</span> &nbsp; Pulse <span className="hand" style={{ fontSize: 20 }}>76</span></div>
            <div>Allergies</div>
            <div style={{ position: "relative", display: "inline-block" }}><span className="hand" style={{ fontSize: 20 }}>Penicillin, rash</span><Ring style={{ left: -14, top: -6, width: "calc(100% + 28px)" }} /></div>
            <div>History &nbsp; &#9745; Diabetes &nbsp; &#9745; Hypertension</div>
            <div>Plan</div>
            <div><span className="hand" style={{ fontSize: 19 }}>Tab Augmentin 625 1-0-1 x 5d</span></div>
            <div style={{ height: 32, borderBottom: "1px solid #E6E8E3" }} />
            <div style={{ height: 32, borderBottom: "1px solid #E6E8E3" }} />
          </div>
          <div className="record-pop" style={{ position: "absolute", right: 0, top: 150, width: 330, background: "var(--green)", color: "#fff", borderRadius: 16, padding: "22px 24px", boxShadow: "0 30px 60px -20px rgba(13,74,58,.55)" }}>
            <div className="small" style={{ color: "var(--green-mute)" }}>Patient record, updated just now</div>
            <div style={{ fontSize: 26, fontWeight: 800, letterSpacing: "-.02em", marginTop: 4 }}>Simran Sharma, 71</div>
            <div style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: "8px 16px", marginTop: 16, fontSize: 14 }}>
              <span style={{ color: "var(--green-mute)" }}>Blood pressure</span><span>138/84 mmHg</span>
              <span style={{ color: "var(--green-mute)" }}>Pulse</span><span>76 /min</span>
              <span style={{ color: "var(--green-mute)" }}>Conditions</span><span>Diabetes, hypertension</span>
            </div>
            <div style={{ marginTop: 18, background: "#fff", color: "var(--text)", borderRadius: 10, padding: "14px 16px" }}>
              <div style={{ fontWeight: 700, color: "var(--red)" }}>Augmentin is a penicillin</div>
              <div className="small muted" style={{ marginTop: 3 }}>She is allergic to penicillin. Check the prescription before it goes out.</div>
            </div>
          </div>
        </div>
      </section>

      <section className="band" id="how">
        <div className="grid-2" style={{ gridTemplateColumns: "minmax(0,.8fr) minmax(0,1.2fr)", gap: 64 }}>
          <div>
            <h2>It shows what was on the paper, and what it saved.</h2>
            <p style={{ fontSize: 18, color: "var(--green-soft)", marginTop: 22, maxWidth: "26em" }}>Doctors write 0 like o and 1 like l. MediScan knows which fields take digits, dates or drug names, fixes the obvious slips, and asks a person when it isn't sure.</p>
          </div>
          <div className="table-wrap">
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 16, color: "#fff" }}>
              <thead><tr style={{ color: "var(--green-mute)", textAlign: "left", fontSize: 14 }}>
                <th style={{ fontWeight: 500, paddingBottom: 14 }}>Field</th><th style={{ fontWeight: 500, paddingBottom: 14 }}>On the paper</th>
                <th style={{ fontWeight: 500, paddingBottom: 14 }}>Saved as</th><th style={{ fontWeight: 500, paddingBottom: 14 }}>Why</th></tr></thead>
              <tbody>
                {READS.map(([f, paper, saved, why]) => (
                  <tr key={f} style={{ borderTop: "1px solid rgba(255,255,255,.18)" }}>
                    <td style={{ padding: "16px 12px 16px 0" }}>{f}</td>
                    <td><span className="hand" style={{ color: "#B9C6FF", fontSize: 22 }}>{paper}</span></td>
                    <td style={{ fontWeight: 700, color: saved ? "#fff" : "#FFC870" }}>{saved || "Ask a person"}</td>
                    <td style={{ color: "var(--green-mute)", fontSize: 14 }}>{why}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="pub-section" id="who">
        <h2 className="big" style={{ maxWidth: "14em" }}>One set of papers, three people who need different answers.</h2>
        <div className="role-grid">
          <div className="role" style={{ background: "var(--green-tint)" }}>
            <h3>The doctor sees what changed</h3>
            <p className="muted" style={{ maxWidth: "30em" }}>Allergy clashes, drug interactions and lab values going the wrong way, each next to the scan it came from.</p>
            <div style={{ marginTop: "auto", background: "#fff", borderRadius: 12, padding: "16px 18px" }} className="spread">
              <span><b>Sneha Bhatia, 53</b><span className="muted small" style={{ display: "block" }}>Potassium up three times in a row</span></span>
              <b style={{ color: "var(--red)", fontSize: 24 }}>5.9</b>
            </div>
          </div>
          <div className="role" style={{ background: "var(--dark)", color: "#fff" }}>
            <h3>The insurer sees what's payable</h3>
            <p style={{ color: "#B5BBB8" }}>Waiting periods, room-rent caps, non-payable items and mismatched dates, checked against IRDAI rules.</p>
            <div style={{ marginTop: "auto" }}><div className="small" style={{ color: "#B5BBB8" }}>Payable on a sample claim</div><div style={{ fontSize: 48, fontWeight: 800, letterSpacing: "-.03em" }}>₹1,43,910</div></div>
          </div>
          <div className="role" style={{ gridColumn: "1 / -1", minHeight: 0, background: "#fff", border: "1.5px solid var(--text)", display: "grid", gridTemplateColumns: "1fr auto", gap: 28, alignItems: "center" }}>
            <div><h3>The patient sees what's missing</h3><p className="muted" style={{ maxWidth: "36em" }}>No phone calls to the TPA desk. If a paper is missing, the app says which one and lets them photograph it.</p></div>
            <Link className="btn primary" to="/login">Open the patient view</Link>
          </div>
        </div>
      </section>

      <section className="facts" id="tested">
        <div><h3>Tested on forms with known answers</h3><p className="muted small" style={{ marginTop: 8 }}>We wrote a generator that labels every field, because the original dataset's labels were broken.</p></div>
        <div><h3>Checkboxes read correctly on 98 to 100% of forms</h3><p className="muted small" style={{ marginTop: 8 }}>Read from the ink inside each box, not from OCR text.</p></div>
        <div><h3>Every planted claim problem was caught</h3><p className="muted small" style={{ marginTop: 8 }}>21 of 21 across 30 test claims, and every clean claim passed.</p></div>
      </section>
      <footer className="pub-foot">
        <span>MediScan AI, capstone project CPG 36, Thapar Institute of Engineering and Technology</span>
        <span>Reads with Unlimited-OCR on GPU, Tesseract as backup</span>
      </footer>
    </div>
  );
}
