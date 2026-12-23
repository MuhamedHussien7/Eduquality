import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "./AuthContext.jsx";

function NavIcon({ name }) {
  const common = {
    width: 20,
    height: 20,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round",
    strokeLinejoin: "round",
    "aria-hidden": true,
  };

  const paths = {
    home: <><path d="m3 10 9-7 9 7" /><path d="M5 9v11h14V9M9 20v-6h6v6" /></>,
    structure: <><rect x="3" y="4" width="7" height="6" rx="1.5" /><rect x="14" y="4" width="7" height="6" rx="1.5" /><rect x="8.5" y="15" width="7" height="6" rx="1.5" /><path d="M6.5 10v2.5h11V10M12 12.5V15" /></>,
    calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18M8 14h.01M12 14h.01M16 14h.01M8 17h.01M12 17h.01" /></>,
    survey: <><rect x="5" y="3" width="14" height="18" rx="2" /><path d="M9 8h6M9 12h6M9 16h3M3 7v13a2 2 0 0 0 2 2" /></>,
    quality: <><path d="m12 3 2.2 1.5 2.7-.1 1.1 2.5 2.2 1.6-.7 2.6.7 2.6-2.2 1.6-1.1 2.5-2.7-.1L12 20l-2.2-1.5-2.7.1L6 16.1l-2.2-1.6.7-2.6-.7-2.6L6 7.7l1.1-2.5 2.7.1L12 3Z" /><path d="m9 12 2 2 4-4" /></>,
    import: <><path d="M12 15V3m-4 4 4-4 4 4" /><path d="M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5" /></>,
    collapse: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16m6-11-2 3 2 3" /></>,
    expand: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16m6-11 2 3-2 3" /></>,
  };

  return <svg {...common}>{paths[name] || null}</svg>;
}

export default function Layout() {
  const { user, logout, can } = useAuth();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(false);

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  const links = {
    home: { to: "/", label: "الرئيسية", icon: "home", end: true },
    structure: { to: "/structure", label: "الهيكل الأكاديمي", icon: "structure" },
    calendar: { to: "/calendar", label: "التقويم الدراسي", icon: "calendar" },
    surveys: { to: "/surveys", label: "الاستبيانات", icon: "survey" },
    quality: { to: "/quality", label: "معايير الجودة", icon: "quality" },
    import: { to: "/import", label: "استيراد البيانات", icon: "import" },
  };

  const renderLink = (key) => {
    const item = links[key];
    return (
      <NavLink
        key={key}
        to={item.to}
        end={item.end}
        title={collapsed ? item.label : undefined}
        aria-label={item.label}
      >
        <NavIcon name={item.icon} />
        <span className="sidebar__link-label">{item.label}</span>
      </NavLink>
    );
  };

  const fullName = [user.first_name, user.last_name].filter(Boolean).join(" ");
  const initials = [user.first_name, user.last_name]
    .filter(Boolean)
    .map((part) => part[0])
    .join("")
    .slice(0, 2);

  return (
    <div className="page">
      <header className="top">
        <div className="brand-lockup">
  <span className="brand-mark" aria-hidden="true">

<svg viewBox="0 0 48 48" fill="none">
  <path
    d="M4 16 24 7 44 16 24 25 4 16Z"
    stroke="currentColor"
    strokeWidth="2.8"
    strokeLinejoin="round"
  />
  <path
    d="M11 20.5V29C17 35 31 35 37 29V20.5"
    stroke="currentColor"
    strokeWidth="2.8"
    strokeLinecap="round"
    strokeLinejoin="round"
  />
  <path
    d="M44 16V26"
    stroke="currentColor"
    strokeWidth="2.5"
    strokeLinecap="round"
  />
  <circle cx="44" cy="28" r="2" fill="#35d6bd" />
  <circle cx="34" cy="34" r="10" fill="#35d6bd" />
  <path
    d="m29.5 34 3 3 6-7"
    stroke="#ffffff"
    strokeWidth="2.6"
    strokeLinecap="round"
    strokeLinejoin="round"
  />
</svg>
  </span>
  <span className="brand">EduQuality AI</span>
</div>
        <span className="brand-sub">منصة إدارة جودة التعليم</span>
        <span className="top__spacer" />
        <span className="top__user">{fullName}</span>
        <button type="button" className="btn btn--ghost top__logout" onClick={handleLogout}>
          <svg className="top__logout-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M10 17l5-5-5-5" />
            <path d="M15 12H3" />
            <path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />
          </svg>
          تسجيل الخروج
        </button>
      </header>

      <div className={`app-shell${collapsed ? " app-shell--collapsed" : ""}`}>
        <aside className={`sidebar${collapsed ? " sidebar--collapsed" : ""}`}>
          <div className="sidebar__top">
            <div className="sidebar__eyebrow">مساحة العمل</div>
            <button
              type="button"
              className="sidebar__toggle"
              onClick={() => setCollapsed((value) => !value)}
              aria-label={collapsed ? "توسيع القائمة الجانبية" : "تصغير القائمة الجانبية"}
              aria-expanded={!collapsed}
              title={collapsed ? "توسيع القائمة" : "تصغير القائمة"}
            >
              <NavIcon name={collapsed ? "expand" : "collapse"} />
            </button>
          </div>

          <nav className="nav" aria-label="التنقل الرئيسي">
            <div className="nav__group">
              <div className="nav__group-title">الرئيسية</div>
              {renderLink("home")}
            </div>

            <div className="nav__group">
              <div className="nav__group-title">الإدارة الأكاديمية</div>
              {renderLink("structure")}
              {renderLink("calendar")}
              {(can("survey.generate") || can("survey.view_results")) && renderLink("surveys")}
            </div>

            {(can("framework.manage") || can("compliance.view") || can("data.import")) && (
              <div className="nav__group">
                <div className="nav__group-title">الجودة والبيانات</div>
                {(can("framework.manage") || can("compliance.view")) && renderLink("quality")}
                {can("data.import") && renderLink("import")}
              </div>
            )}
          </nav>

          <div className="sidebar__footer">
            <div className="sidebar__avatar" aria-hidden="true">{initials || "U"}</div>
            <div className="sidebar__user">
              <strong>{fullName || "مستخدم"}</strong>
              <span>حساب المنصة</span>
            </div>
          </div>
        </aside>

        <main className="workspace">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
