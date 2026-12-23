import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext.jsx";

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email.trim(), password);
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

  return (
    <main className="login-page" dir="rtl">
      <section className="login__form-side">
        <div className="login__form-wrap">
          <div className="login__brand">
            <span className="login__brand-mark" aria-hidden="true">
              <svg viewBox="0 0 40 40" fill="none">
                <path d="M20 4.5 23.8 16.2 35.5 20l-11.7 3.8L20 35.5l-3.8-11.7L4.5 20l11.7-3.8L20 4.5Z" stroke="currentColor" strokeWidth="2.2" strokeLinejoin="round"/>
                <circle cx="20" cy="20" r="4" fill="currentColor"/>
              </svg>
            </span>
            <span>EduQuality <b>AI</b></span>
          </div>

          <div className="login__intro">
            <span className="login__eyebrow">مرحباً بعودتك</span>
            <h1>تسجيل الدخول</h1>
            <p>سجّل الدخول إلى حسابك لمتابعة وإدارة منظومة جودة التعليم.</p>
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
              {!busy && (
                <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path d="M5 12h14m-6-6 6 6-6 6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
              )}
            </button>
          </form>

          <p className="login__secure">
            <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="M10 2.5 16 5v4.7c0 3.7-2.5 6.3-6 7.8-3.5-1.5-6-4.1-6-7.8V5l6-2.5Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"/>
              <path d="m7.5 9.8 1.7 1.7 3.4-3.6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
            تسجيل دخول آمن ومخصص للمستخدمين المصرح لهم
          </p>
        </div>
      </section>

      <aside className="login__visual" aria-label="EduQuality AI">
        <div className="login__visual-glow login__visual-glow--one" />
        <div className="login__visual-glow login__visual-glow--two" />
        <div className="login__visual-content">
          <span className="login__visual-tag">
            <i />
            AI-POWERED QUALITY MANAGEMENT
          </span>
          <h2>نحو جودة تعليمية<br /><span>أكثر ذكاءً.</span></h2>
          <p>منصة موحدة لدعم متابعة معايير الجودة وتحليل البيانات واتخاذ قرارات تطوير مبنية على المعرفة.</p>

          <div className="login__visual-art" aria-hidden="true">
            <div className="login__orbit login__orbit--one" />
            <div className="login__orbit login__orbit--two" />
            <div className="login__orbit login__orbit--three" />
            <span className="login__spark login__spark--one" />
            <span className="login__spark login__spark--two" />
            <span className="login__spark login__spark--three" />
            <div className="login__ai-core">
              <span>AI</span>
              <small>EDUQUALITY</small>
            </div>
            <div className="login__float-card login__float-card--top">
              <span className="login__float-icon">✦</span>
              <span><b>تحليل ذكي</b><small>رؤى تدعم التطوير</small></span>
            </div>
            <div className="login__float-card login__float-card--bottom">
              <span className="login__float-check">✓</span>
              <span><b>معايير الجودة</b><small>متابعة منظمة</small></span>
            </div>
          </div>
        </div>
        <div className="login__visual-footer">
          <span>EduQuality AI</span>
          <span>منصة إدارة جودة التعليم</span>
        </div>
      </aside>
    </main>
  );
}
