import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./AuthContext.jsx";
import Layout from "./Layout.jsx";
import Login from "./pages/Login.jsx";
import GoogleCallback from "./pages/GoogleCallback.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Structure from "./pages/Structure.jsx";
import Calendar from "./pages/Calendar.jsx";
import Import from "./pages/Import.jsx";
import Surveys from "./pages/Surveys.jsx";
import GenerateSurveys from "./pages/GenerateSurveys.jsx";
import PublicSurvey from "./pages/PublicSurvey.jsx";
import Results from "./pages/Results.jsx";
import QualityStandards from "./pages/QualityStandards.jsx";
import AcceptInvitation from "./pages/AcceptInvitation.jsx";
import UserManagement from "./pages/UserManagement.jsx";

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <p className="center-note">جاري التحميل…</p>;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/auth/google/callback" element={<GoogleCallback />} />
      <Route path="/accept-invitation" element={<AcceptInvitation />} />
      <Route path="/s/:token" element={<PublicSurvey />} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/structure" element={<Structure />} />
        <Route path="/calendar" element={<Calendar />} />
        <Route path="/quality" element={<QualityStandards />} />
        <Route path="/import" element={<Import />} />
        <Route path="/users" element={<UserManagement />} />
        <Route path="/surveys" element={<Surveys />} />
        <Route path="/surveys/new" element={<GenerateSurveys />} />
        <Route path="/surveys/:id/results" element={<Results />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
