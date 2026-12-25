import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api.js";

export default function AcceptInvitation() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const token = params.get("token") || "";

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    if (!token) return setError("رابط الدعوة غير صالح.");
    if (password.length < 8) return setError("كلمة المرور يجب ألا تقل عن 8 أحرف.");
    if (password !== confirm) return setError("كلمتا المرور غير متطابقتين.");
    setBusy(true);
    try {
      await api.acceptInvitation(token, password);
      navigate("/login", { replace: true, state: { invitationAccepted: true } });
    } catch (err) {
      setError(err.detail || "تعذر تفعيل الدعوة. ربما انتهت صلاحيتها أو تم استخدامها.");
    } finally {
      setBusy(false);
    }
  };

  const passwordStrength = password.length >= 12 ? "قوية" : password.length >= 8 ? "مقبولة" : "أدخل 8 أحرف على الأقل";

  return (
    <main className="login-page activation-page" dir="rtl">
      <section className="login__form-side activation__form-side">
        <div className="login__form-wrap activation__form-wrap">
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

          <div className="login__intro activation__intro">
            <span className="login__eyebrow">مرحباً بك في EduQuality AI</span>
            <h1>فعّل حسابك</h1>
            <p>خطوة واحدة تفصلك عن مساحة عملك. أنشئ كلمة مرور آمنة للبدء.</p>
          </div>

          <form className="login__card activation__card" onSubmit={submit}>
            <div className="activation__secure-note">
              <span className="activation__secure-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none">
                  <path d="M12 3 19 6v5.5c0 4.3-2.9 7.4-7 9.5-4.1-2.1-7-5.2-7-9.5V6l7-3Z" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round"/>
                  <path d="m9 12 2 2 4-4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
              </span>
              <span><b>تأمين حسابك</b><small>اختر كلمة مرور يصعب تخمينها.</small></span>
            </div>

            <div className="login__field activation__field">
              <label htmlFor="activation-password">كلمة المرور الجديدة</label>
              <div className="activation__input-wrap">
                <input id="activation-password" type={showPassword ? "text" : "password"} autoComplete="new-password"
                  minLength={8} maxLength={72} required value={password}
                  onChange={(e) => setPassword(e.target.value)} placeholder="8 أحرف على الأقل" />
                <button className="activation__visibility" type="button" onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? "إخفاء كلمة المرور" : "إظهار كلمة المرور"}>
                  {showPassword ? "إخفاء" : "إظهار"}
                </button>
              </div>
              <div className="activation__strength">
                <span className={password.length >= 8 ? "is-active" : ""}><i /></span>
                <small>{passwordStrength}</small>
              </div>
            </div>

            <div className="login__field activation__field">
              <label htmlFor="activation-confirm">تأكيد كلمة المرور</label>
              <div className="activation__input-wrap">
                <input id="activation-confirm" type={showConfirm ? "text" : "password"} autoComplete="new-password"
                  minLength={8} maxLength={72} required value={confirm}
                  onChange={(e) => setConfirm(e.target.value)} placeholder="أعد كتابة كلمة المرور" />
                <button className="activation__visibility" type="button" onClick={() => setShowConfirm((value) => !value)}
                  aria-label={showConfirm ? "إخفاء كلمة المرور" : "إظهار كلمة المرور"}>
                  {showConfirm ? "إخفاء" : "إظهار"}
                </button>
              </div>
            </div>

            {error && <p className="form-error" role="alert">{error}</p>}

            <button type="submit" className="btn login__submit activation__submit" disabled={busy}>
              {busy ? "جارٍ تفعيل الحساب…" : "تفعيل الحساب"}
              {!busy && <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/></svg>}
            </button>
          </form>

          <p className="login__secure activation__footer">
            <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="M10 2.5 16 5v4.7c0 3.7-2.5 6.3-6 7.8-3.5-1.5-6-4.1-6-7.8V5l6-2.5Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"/>
              <path d="m7.5 9.8 1.7 1.7 3.4-3.6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
            تفعيل آمن لحسابك عبر رابط دعوة مخصص
          </p>
        </div>
      </section>

      <aside className="login__visual activation__visual" aria-label="EduQuality AI">
        <div className="login__visual-glow login__visual-glow--one" />
        <div className="login__visual-glow login__visual-glow--two" />
        <div className="login__visual-content">
          <span className="login__visual-tag"><i /> AI-POWERED QUALITY MANAGEMENT</span>
          <h2>ابدأ رحلتك نحو<br /><span>جودة أكثر ذكاءً.</span></h2>
          <p>مساحة موحدة للتعاون ومتابعة معايير الجودة وتحويل البيانات إلى رؤى تدعم التطوير الأكاديمي.</p>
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
