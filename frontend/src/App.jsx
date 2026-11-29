import React, { createContext, useContext, useEffect, useState } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api, token } from "./api.js";
import Shell from "./components/Shell.jsx";
import Login from "./pages/Login.jsx";
import Home from "./pages/Home.jsx";
import PatientPage from "./pages/Patient.jsx";
import ReviewQueue from "./pages/ReviewQueue.jsx";
import DocumentReview from "./pages/DocumentReview.jsx";
import Upload from "./pages/Upload.jsx";
import ClaimsList from "./pages/ClaimsList.jsx";
import ClaimPage from "./pages/Claim.jsx";
import ReviewerClaim from "./pages/ReviewerClaim.jsx";
import Admin from "./pages/Admin.jsx";
import MyRecord from "./pages/MyRecord.jsx";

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
  const logout = () => { token.set(null); setUser(null); nav("/login"); };
  if (!user) {
    return (
      <Routes>
        <Route path="*" element={<Login onLogin={() => { load(); nav("/"); }} />} />
      </Routes>
    );
  }
  const r = user.role;
  const staff = r === "clinician" || r === "admin";
  return (
    <UserCtx.Provider value={{ user, logout }}>
      <Shell>
        <Routes>
          <Route path="/login" element={<Navigate to={HOME[r]} />} />
          {staff && <Route path="/" element={<Home />} />}
          {staff && <Route path="/patients/:id" element={<PatientPage />} />}
          {staff && <Route path="/review" element={<ReviewQueue />} />}
          {(staff || r === "insurance_reviewer") && <Route path="/documents/:id" element={<DocumentReview />} />}
          {staff && <Route path="/upload" element={<Upload />} />}
          {r !== "insurance_reviewer" && <Route path="/claims" element={<ClaimsList />} />}
          {r !== "insurance_reviewer" && <Route path="/claims/:id" element={<ClaimPage />} />}
          {(r === "insurance_reviewer" || r === "admin") && <Route path="/review/claims" element={<ReviewerClaim />} />}
          {(r === "insurance_reviewer" || r === "admin") && <Route path="/review/claims/:id" element={<ReviewerClaim />} />}
          {r === "admin" && <Route path="/admin" element={<Admin />} />}
          {r === "patient" && <Route path="/me" element={<MyRecord />} />}
          {r === "patient" && <Route path="/me/documents/:id" element={<DocumentReview readOnly />} />}
          <Route path="*" element={<Navigate to={HOME[r]} />} />
        </Routes>
      </Shell>
    </UserCtx.Provider>
  );
}
