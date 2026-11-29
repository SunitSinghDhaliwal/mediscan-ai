import React, { createContext, useContext, useEffect, useState } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api, token } from "./api.js";
import Shell from "./components/Shell.jsx";
import Landing from "./pages/Landing.jsx";
import Login from "./pages/Login.jsx";
import Today from "./pages/Home.jsx";
import Patients from "./pages/Patients.jsx";
import PatientPage from "./pages/Patient.jsx";
import ReviewQueue from "./pages/ReviewQueue.jsx";
import DocumentReview from "./pages/DocumentReview.jsx";
import Upload from "./pages/Upload.jsx";
import ClaimsList from "./pages/ClaimsList.jsx";
import ClaimPage from "./pages/Claim.jsx";
import ReviewerClaim, { Decided } from "./pages/ReviewerClaim.jsx";
import Rules from "./pages/Rules.jsx";
import Admin from "./pages/Admin.jsx";
import MyClaims, { MyRecord } from "./pages/MyRecord.jsx";

export const UserCtx = createContext(null);
export const useUser = () => useContext(UserCtx);

const HOME = { clinician: "/", admin: "/", insurance_reviewer: "/review/claims", patient: "/me" };

export default function App() {
  const [user, setUser] = useState(undefined);
  const nav = useNavigate();

  const load = () => {
    if (!token.get()) return setUser(null);
    api.get("/api/auth/me").then(setUser).catch(() => setUser(null));
  };
  useEffect(load, []);

  if (user === undefined) return null;
  const logout = () => { token.set(null); setUser(null); nav("/"); };
  if (!user) {
    return (
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login onLogin={() => { load(); nav("/"); }} />} />
        <Route path="*" element={<Navigate to="/login" />} />
      </Routes>
    );
  }
  const r = user.role;
  const staff = r === "clinician" || r === "admin";
  const insurer = r === "insurance_reviewer" || r === "admin";
  return (
    <UserCtx.Provider value={{ user, logout }}>
      <Shell>
        <Routes>
          <Route path="/login" element={<Navigate to={HOME[r]} />} />
          {staff && <Route path="/" element={<Today />} />}
          {staff && <Route path="/patients" element={<Patients />} />}
          {staff && <Route path="/patients/:id" element={<PatientPage />} />}
          {staff && <Route path="/review" element={<ReviewQueue />} />}
          {(staff || r === "insurance_reviewer") && <Route path="/documents/:id" element={<DocumentReview />} />}
          {staff && <Route path="/upload" element={<Upload />} />}
          {r !== "insurance_reviewer" && <Route path="/claims" element={<ClaimsList />} />}
          {r !== "insurance_reviewer" && <Route path="/claims/:id" element={<ClaimPage />} />}
          {insurer && <Route path="/review/claims" element={<ReviewerClaim />} />}
          {insurer && <Route path="/review/claims/:id" element={<ReviewerClaim />} />}
          {insurer && <Route path="/review/decided" element={<Decided />} />}
          {insurer && <Route path="/rules" element={<Rules />} />}
          {r === "admin" && <Route path="/admin" element={<Admin />} />}
          {r === "patient" && <Route path="/me" element={<MyClaims />} />}
          {r === "patient" && <Route path="/me/record" element={<MyRecord />} />}
          {r === "patient" && <Route path="/me/documents/:id" element={<DocumentReview readOnly />} />}
          <Route path="*" element={<Navigate to={HOME[r]} />} />
        </Routes>
      </Shell>
    </UserCtx.Provider>
  );
}
