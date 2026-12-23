
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../AuthContext.jsx";

export default function GoogleCallback() {
  const { loginWithGoogle } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [error, setError] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const code = searchParams.get("code");
    const googleError = searchParams.get("error");

    window.history.replaceState(
      window.history.state,
      "",
      window.location.pathname
    );

    if (googleError) {
      setError(getErrorMessage(googleError));
      return;
    }

    if (!code) {
      setError("لم يتم استلام بيانات تسجيل الدخول من Google.");
      return;
    }

    loginWithGoogle(code)
      .then(() => navigate("/", { replace: true }))
      .catch((err) => {
        if (err.status === 401) {
          setError("انتهت صلاحية عملية تسجيل الدخول أو أن الكود غير صالح. حاول مرة أخرى.");
        } else {
          setError("حدث خطأ أثناء إكمال تسجيل الدخول. حاول مرة أخرى.");
        }
      });
  }, [loginWithGoogle, navigate, searchParams]);

  return (
    <main className="login-page">
      <section className="login-card">
        {!error ? (
          <>
            <h2>جاري تسجيل الدخول</h2>
            <p>يرجى الانتظار، جارٍ التحقق من حساب Google الخاص بك...</p>
          </>
        ) : (
          <>
            <h2>تعذر تسجيل الدخول</h2>
            <p role="alert">{error}</p>
            <Link to="/login">العودة إلى صفحة تسجيل الدخول</Link>
          </>
        )}
      </section>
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
