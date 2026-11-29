import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Loading } from "../components/bits.jsx";
import { RecordView } from "./Patient.jsx";

export default function MyRecord() {
  const [rec, setRec] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/api/patients/me").then(setRec).catch((e) => setErr(e.message)); }, []);
  if (err) return <div className="notice warn">{err}</div>;
  if (!rec) return <Loading />;
  return (
    <>
      <div className="notice ok" style={{ marginRight: 60 }}>Your record shows documents your doctor has reviewed. Alerts are for your care team - talk to your doctor about any of them.</div>
      <RecordView rec={rec} docLink={(d) => `/me/documents/${d}`} actions={null} />
    </>
  );
}
