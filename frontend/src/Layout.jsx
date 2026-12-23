import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "./AuthContext.jsx";

export default function Layout() {
  const { user, logout, can } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="page">
      <header className="top">
        <span className="brand">EduQuality AI</span>
        <span className="brand-sub">منصة إدارة جودة التعليم</span>
        <span className="top__spacer" />
        <span className="top__user">{user.first_name} {user.last_name}</span>
        <button type="button" className="btn btn--ghost" onClick={handleLogout}>
          تسجيل الخروج
        </button>
      </header>
      <div className="app-shell">
        <aside className="sidebar">
          <div className="sidebar__eyebrow">القائمة الرئيسية</div>
          <nav className="nav" aria-label="التنقل الرئيسي">
            <NavLink to="/" end>الرئيسية</NavLink>
            <NavLink to="/structure">الهيكل الأكاديمي</NavLink>
            <NavLink to="/calendar">التقويم الدراسي</NavLink>
            {(can("survey.generate") || can("survey.view_results")) && <NavLink to="/surveys">الاستبيانات</NavLink>}
            {(can("framework.manage") || can("compliance.view")) && <NavLink to="/quality">معايير الجودة</NavLink>}
            {can("data.import") && <NavLink to="/import">استيراد البيانات</NavLink>}
          </nav>
        </aside>
        <main className="workspace">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
