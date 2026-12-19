import { Navigate, Route, Routes } from "react-router-dom";
import { ROLE_HOME, primaryRole, useAuth } from "./auth";
import Layout from "./components/Layout";
import AssessmentForm from "./pages/AssessmentForm";
import CasePage from "./pages/CasePage";
import Coordinator from "./pages/Coordinator";
import DoctorHome from "./pages/DoctorHome";
import HospitalHome from "./pages/HospitalHome";
import HospitalReferral from "./pages/HospitalReferral";
import Login from "./pages/Login";
import SpecialistCase from "./pages/SpecialistCase";
import SpecialistHome from "./pages/SpecialistHome";

function RequireRole({ roles, children }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.some((r) => user.roles?.includes(r))) {
    return <Navigate to={ROLE_HOME[primaryRole(user)] || "/login"} replace />;
  }
  return children;
}

function Home() {
  const { user } = useAuth();
  return <Navigate to={user ? ROLE_HOME[primaryRole(user)] || "/login" : "/login"} replace />;
}

export default function App() {
  const doctor = (el) => <RequireRole roles={["duty_doctor"]}>{el}</RequireRole>;
  const neuro = (el) => <RequireRole roles={["neurosurgeon"]}>{el}</RequireRole>;
  const hosp = (el) => <RequireRole roles={["receiving_hospital"]}>{el}</RequireRole>;
  const coord = (el) => (
    <RequireRole roles={["district_coordinator", "admin"]}>{el}</RequireRole>);

  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/doctor" element={doctor(<DoctorHome />)} />
        <Route path="/doctor/new" element={doctor(<AssessmentForm />)} />
        <Route path="/doctor/case/:caseId" element={doctor(<CasePage />)} />
        <Route path="/doctor/case/:caseId/reassess" element={doctor(<AssessmentForm />)} />
        <Route path="/specialist" element={neuro(<SpecialistHome />)} />
        <Route path="/specialist/:consultationId" element={neuro(<SpecialistCase />)} />
        <Route path="/hospital" element={hosp(<HospitalHome />)} />
        <Route path="/hospital/referrals/:referralId" element={hosp(<HospitalReferral />)} />
        <Route path="/coordinator" element={coord(<Coordinator />)} />
      </Route>
      <Route path="*" element={<Home />} />
    </Routes>
  );
}
