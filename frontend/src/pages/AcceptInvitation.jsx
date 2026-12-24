import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api.js";

export default function AcceptInvitation() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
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

  return (
    <main className="main main--wide">
      <section className="card" style={{ maxWidth: 520, margin: "8vh auto", padding: 28 }}>
        <p className="eyebrow">EduQuality AI</p>
        <h1>تفعيل الحساب</h1>
        <p className="muted">أنشئ كلمة مرور آمنة لإكمال تفعيل حسابك.</p>
        <form className="form-grid" onSubmit={submit}>
          <label>كلمة المرور الجديدة
            <input type="password" autoComplete="new-password" minLength={8} maxLength={72}
              required value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <label>تأكيد كلمة المرور
            <input type="password" autoComplete="new-password" minLength={8} maxLength={72}
              required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </label>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="btn" type="submit" disabled={busy}>{busy ? "جارٍ التفعيل…" : "تفعيل الحساب"}</button>
        </form>
      </section>
    </main>
  );
}
