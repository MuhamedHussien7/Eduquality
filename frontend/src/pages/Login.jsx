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
          : "تعذر الاتصال بالخادم. تأكدي أن المشروع يعمل وحاولي مرة أخرى."
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <form className="login__card" onSubmit={submit}>
        <span className="brand">EduQuality AI</span>
        <h1>تسجيل الدخول</h1>

        <label htmlFor="email">البريد الإلكتروني</label>
        <input id="email" type="email" dir="ltr" autoComplete="username" required
               value={email} onChange={(e) => setEmail(e.target.value)} />

        <label htmlFor="password">كلمة المرور</label>
        <input id="password" type="password" dir="ltr" autoComplete="current-password" required
               value={password} onChange={(e) => setPassword(e.target.value)} />

        {error && <p className="form-error" role="alert">{error}</p>}

        <button type="submit" className="btn" disabled={busy}>
          {busy ? "جاري الدخول…" : "دخول"}
        </button>
      </form>
    </div>
  );
}
