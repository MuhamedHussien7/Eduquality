import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext.jsx";

const API_BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

const ROLES = [
  { code: "super_admin", title: "Super Admin", subtitle: "مدير النظام", icon: "⚙", description: "إدارة النظام بالكامل" },
  { code: "dean", title: "Dean", subtitle: "عميد الكلية", icon: "▤", description: "متابعة وإدارة شؤون الكلية" },
  { code: "vice_dean", title: "Vice Dean", subtitle: "وكيل الكلية", icon: "◇", description: "متابعة قطاعات الكلية" },
  { code: "dept_head", title: "Head of Department", subtitle: "رئيس القسم", icon: "▥", description: "إدارة ومتابعة شؤون القسم" },
  { code: "quality_officer", title: "Quality Officer", subtitle: "مسؤول الجودة", icon: "✓", description: "إدارة معايير الجودة ومتابعتها" },
  { code: "faculty_member", title: "Faculty Member", subtitle: "عضو هيئة التدريس", icon: "▧", description: "متابعة المقررات والأدلة" },
  { code: "student", title: "Student", subtitle: "طالب", icon: "⌂", description: "الوصول إلى الخدمات الطلابية" },
];

export default function Login() {
  const { user, login, logout } = useAuth();
  const navigate = useNavigate();
  const [selectedRole, setSelectedRole] = useState(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const chooseRole = (role) => {
    setSelectedRole(role);
    setError("");
  };

  const backToRoles = () => {
    setSelectedRole(null);
    setPassword("");
    setError("");
  };

  const submit = async (e) => {
    e.preventDefault();
    if (!selectedRole) return;
    setError("");
    setBusy(true);

    try {
      const authenticatedUser = await login(email.trim(), password);
      const hasSelectedRole = authenticatedUser?.roles?.some(
        (role) => role.code === selectedRole.code
      );

      if (!hasSelectedRole) {
        logout();
        setError("تم التحقق من الحساب، لكن هذا الحساب لا يمتلك الدور المختار. اختر الدور الصحيح أو تواصل مع مسؤول النظام.");
        return;
      }

      navigate("/", { replace: true });
    } catch (err) {
      setError(
        err.status === 401
          ? "البريد الإلكتروني أو كلمة المرور غير صحيحة."
          : "تعذر الاتصال بالخادم. تأكد أن المشروع يعمل وحاول مرة أخرى."
      );
    } finally {
      setBusy(false);
    }
  };

  const googleLogin = () => {
    if (!selectedRole) return;
    sessionStorage.setItem("eduquality_login_role", selectedRole.code);
    window.location.href = API_BASE + "/api/v1/auth/google/login";
  };

  return (
    <main className="login-page" dir="rtl">
      <section className="login__form-side">
        <div className="login__form-wrap">
          <div className="login__brand">
            <span className="login__brand-mark" aria-hidden="true">
              <svg viewBox="0 0 48 48" fill="none">
                <path d="M4 16 24 7 44 16 24 25 4 16Z" stroke="currentColor" strokeWidth="2.8" strokeLinejoin="round" />
                <path d="M11 20.5V29C17 35 31 35 37 29V20.5" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M44 16V26" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
                <circle cx="44" cy="28" r="2" fill="#35d6bd" />
                <circle cx="34" cy="34" r="10" fill="#35d6bd" />
                <path d="m29.5 34 3 3 6-7" stroke="#ffffff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </span>
            <span>EduQuality <b>AI</b></span>
          </div>

          {!selectedRole ? (
            <>
              <div className="login__intro login__intro--roles">
                <span className="login__eyebrow">مرحباً بك في EduQuality AI</span>
                <h1>اختر نوع حسابك</h1>
                <p>حدد الدور الوظيفي المرتبط بحسابك للانتقال إلى تسجيل الدخول.</p>
              </div>

              <div className="role-grid" aria-label="اختيار نوع الحساب">
                {ROLES.map((role) => (
                  <button
                    type="button"
                    className="role-card"
                    key={role.code}
                    onClick={() => chooseRole(role)}
                  >
                    <span className="role-card__icon" aria-hidden="true">{role.icon}</span>
                    <span className="role-card__copy">
                      <strong>{role.subtitle}</strong>
                      <small>{role.title}</small>
                    </span>
                    <span className="role-card__arrow" aria-hidden="true">←</span>
                  </button>
                ))}
              </div>
              <p className="login__role-hint">اختر الدور المسجل على حسابك في المنصة.</p>
            </>
          ) : (
            <>
              <div className="login__intro login__intro--credentials">
                <button type="button" className="login__back" onClick={backToRoles}>
                  <span aria-hidden="true">→</span> تغيير الدور
                </button>
                <span className="login__eyebrow">تسجيل الدخول الآمن</span>
                <h1>أهلاً بعودتك</h1>
                <p>أدخل بيانات حسابك للمتابعة إلى منظومة جودة التعليم.</p>
              </div>

              <div className="selected-role">
                <span className="selected-role__icon" aria-hidden="true">{selectedRole.icon}</span>
                <span>
                  <strong>{selectedRole.subtitle}</strong>
                  <small>{selectedRole.title}</small>
                </span>
                <button type="button" onClick={backToRoles}>تغيير</button>
              </div>

              <form className="login__card" onSubmit={submit}>
                <div className="login__field">
                  <label htmlFor="email">البريد الإلكتروني</label>
                  <input
                    id="email"
                    type="email"
                    dir="ltr"
                    autoComplete="username"
                    placeholder="name@example.com"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>

                <div className="login__field">
                  <label htmlFor="password">كلمة المرور</label>
                  <input
                    id="password"
                    type="password"
                    dir="ltr"
                    autoComplete="current-password"
                    placeholder="••••••••"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </div>

                {error && <p className="form-error" role="alert">{error}</p>}

                <button type="submit" className="btn login__submit" disabled={busy}>
                  {busy ? "جاري تسجيل الدخول…" : "تسجيل الدخول"}
                  {!busy && <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>}
                </button>

                <div className="login__divider"><span>أو</span></div>

                <button type="button" className="login__google" onClick={googleLogin} disabled={busy}>
                  <svg viewBox="0 0 48 48" width="21" height="21" aria-hidden="true">
                    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5Z" transform="translate(0 4)" />
                    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.73 7.18l7.64 5.93c4.46-4.12 7.13-10.2 7.13-17.58Z" />
                    <path fill="#FBBC05" d="M10.54 28.59a14.4 14.4 0 0 1 0-9.18l-7.98-6.19a23.9 23.9 0 0 0 0 21.56l7.98-6.19Z" transform="translate(0 4)" />
                    <path fill="#34A853" d="M24 44c6.47 0 11.9-2.13 15.86-5.87l-7.64-5.93c-2.12 1.42-4.83 2.26-8.22 2.26-6.26 0-11.57-4.22-13.46-9.91l-7.98 6.19C6.51 38.62 14.62 44 24 44Z" transform="translate(0 4)" />
                  </svg>
                  <span>تسجيل الدخول باستخدام Google</span>
                </button>
              </form>
            </>
          )}

          <p className="login__secure">
            <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="M10 2.5 16 5v4.7c0 3.7-2.5 6.3-6 7.8-3.5-1.5-6-4.1-6-7.8V5l6-2.5Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
              <path d="m7.5 9.8 1.7 1.7 3.4-3.6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            تسجيل دخول آمن ومخصص للمستخدمين المصرح لهم
          </p>
        </div>
      </section>

      <aside className="login__visual" aria-label="EduQuality AI">
        <div className="login__visual-glow login__visual-glow--one" />
        <div className="login__visual-glow login__visual-glow--two" />
        <div className="login__visual-content">
          <span className="login__visual-tag"><i /> AI-POWERED QUALITY MANAGEMENT</span>
          <h2>نحو جودة تعليمية<br /><span>أكثر ذكاءً.</span></h2>
          <p>منصة موحدة لدعم متابعة معايير الجودة وتحليل البيانات واتخاذ قرارات تطوير مبنية على المعرفة.</p>
          <div className="login__visual-art" aria-hidden="true">
            <div className="login__orbit login__orbit--one" />
            <div className="login__orbit login__orbit--two" />
            <div className="login__orbit login__orbit--three" />
            <span className="login__spark login__spark--one" />
            <span className="login__spark login__spark--two" />
            <span className="login__spark login__spark--three" />
            <div className="login__ai-core"><span>AI</span><small>EDUQUALITY</small></div>
            <div className="login__float-card login__float-card--top"><span className="login__float-icon">✦</span><span><b>تحليل ذكي</b><small>رؤى تدعم التطوير</small></span></div>
            <div className="login__float-card login__float-card--bottom"><span className="login__float-check">✓</span><span><b>معايير الجودة</b><small>متابعة منظمة</small></span></div>
          </div>
        </div>
        <div className="login__visual-footer"><span>EduQuality AI</span><span>منصة إدارة جودة التعليم</span></div>
      </aside>
    </main>
  );
}
