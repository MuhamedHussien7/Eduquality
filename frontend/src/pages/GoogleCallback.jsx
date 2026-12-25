import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../AuthContext.jsx";

export default function GoogleCallback() {
  const { loginWithGoogle, logout } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [error, setError] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const code = searchParams.get("code");
    const googleError = searchParams.get("error");
    const selectedRole = sessionStorage.getItem("eduquality_login_role");
    sessionStorage.removeItem("eduquality_login_role");

    window.history.replaceState(window.history.state, "", window.location.pathname);

    if (googleError) {
      setError(getErrorMessage(googleError));
      return;
    }

    if (!code) {
      setError("لم يتم استلام بيانات تسجيل الدخول من Google.");
      return;
    }

    if (!selectedRole) {
      setError("لم يتم تحديد نوع الحساب قبل تسجيل الدخول. ارجع إلى صفحة الدخول واختر دورك.");
      return;
    }

    loginWithGoogle(code)
      .then((authenticatedUser) => {
        const hasSelectedRole = authenticatedUser?.roles?.some(
          (role) => role.code === selectedRole
        );

        if (!hasSelectedRole) {
          logout();
          setError("حساب Google هذا لا يمتلك الدور الذي تم اختياره. ارجع واختر الدور الصحيح.");
          return;
        }

        navigate("/", { replace: true });
      })
      .catch((err) => {
        if (err.status === 401) {
          setError("انتهت صلاحية عملية تسجيل الدخول أو أن الكود غير صالح. حاول مرة أخرى.");
        } else {
          setError("حدث خطأ أثناء إكمال تسجيل الدخول. حاول مرة أخرى.");
        }
      });
  }, [loginWithGoogle, logout, navigate, searchParams]);

  return (
    <main className="login-page" dir="rtl">
      <section className="login__form-side">
        <div className="login__form-wrap">
          <div className="login__brand"><span className="login__brand-mark">✦</span><span>EduQuality <b>AI</b></span></div>
          <div className="login__intro">
            <span className="login__eyebrow">التحقق من الحساب</span>
            <h1>{error ? "تعذر تسجيل الدخول" : "جاري تسجيل الدخول"}</h1>
            <p role={error ? "alert" : undefined}>
              {error || "يرجى الانتظار، جارٍ التحقق من حساب Google ونوع الحساب المختار..."}
            </p>
          </div>
          {error && <Link className="login__callback-link" to="/login">العودة إلى اختيار الدور</Link>}
        </div>
      </section>
      <aside className="login__visual" aria-label="EduQuality AI">
        <div className="login__visual-content">
          <span className="login__visual-tag"><i /> AI-POWERED QUALITY MANAGEMENT</span>
          <h2>نحو جودة تعليمية<br /><span>أكثر ذكاءً.</span></h2>
          <p>منصة موحدة لدعم متابعة معايير الجودة وتحليل البيانات واتخاذ قرارات تطوير مبنية على المعرفة.</p>
        </div>
      </aside>
    </main>
  );
}

function getErrorMessage(error) {
  const messages = {
    google_auth_failed: "فشل التحقق من حساب Google. حاول مرة أخرى.",
    google_account_not_verified: "يجب استخدام حساب Google موثّق البريد الإلكتروني.",
    account_not_found: "هذا البريد الإلكتروني غير مسجل في منصة EduQuality AI أو أن الحساب غير نشط.",
  };

  return messages[error] || "تعذر إكمال تسجيل الدخول باستخدام Google.";
}
