import { useEffect, useMemo, useState } from "react";
import { api, org } from "../api.js";

const emptyForm = {
  email: "", first_name: "", last_name: "", phone: "", role_code: "student",
  university_id: "", faculty_id: "", department_id: "", program_id: "",
  student_code: "", employee_code: "",
};

export default function UserManagement() {
  const [users, setUsers] = useState([]);
  const [roles, setRoles] = useState([]);
  const [universities, setUniversities] = useState([]);
  const [faculties, setFaculties] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [programs, setPrograms] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const selectedRole = roles.find((r) => r.code === form.role_code);
  const facultyOptions = useMemo(
    () => faculties.filter((f) => !form.university_id || String(f.university_id) === String(form.university_id)),
    [faculties, form.university_id]
  );
  const departmentOptions = useMemo(
    () => departments.filter((d) => !form.faculty_id || String(d.faculty_id) === String(form.faculty_id)),
    [departments, form.faculty_id]
  );
  const programOptions = useMemo(
    () => programs.filter((p) => !form.department_id || String(p.department_id) === String(form.department_id)),
    [programs, form.department_id]
  );

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [u, r, unis, fs, ds, ps] = await Promise.all([
        api.managedUsers(), api.managedRoles(), api.universities(),
        org.faculties.list(), org.departments.list(), org.programs.list(),
      ]);
      setUsers(u); setRoles(r); setUniversities(unis);
      setFaculties(fs); setDepartments(ds); setPrograms(ps);
    } catch (err) {
      setError(err.detail || "تعذر تحميل بيانات إدارة الحسابات.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const update = (key, value) => setForm((old) => {
    const next = { ...old, [key]: value };
    if (key === "university_id") next.faculty_id = next.department_id = next.program_id = "";
    if (key === "faculty_id") next.department_id = next.program_id = "";
    if (key === "department_id") next.program_id = "";
    if (key === "role_code") {
      next.student_code = "";
      next.employee_code = "";
    }
    return next;
  });

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      const payload = {
        ...form,
        university_id: Number(form.university_id),
        faculty_id: form.faculty_id ? Number(form.faculty_id) : null,
        department_id: form.department_id ? Number(form.department_id) : null,
        program_id: form.program_id ? Number(form.program_id) : null,
        phone: form.phone || null,
        student_code: form.student_code || null,
        employee_code: form.employee_code || null,
      };
      await api.inviteUser(payload);
      setForm(emptyForm);
      setMessage("تم إنشاء الحساب وإرسال دعوة التفعيل عبر البريد الإلكتروني.");
      await load();
    } catch (err) {
      setError(err.detail || "تعذر إنشاء الدعوة.");
    } finally {
      setBusy(false);
    }
  };

  const changeStatus = async (user) => {
    setError(""); setMessage("");
    try {
      await api.setUserStatus(user.id, !user.is_active);
      await load();
    } catch (err) { setError(err.detail || "تعذر تحديث حالة الحساب."); }
  };

  const resend = async (user) => {
    setError(""); setMessage("");
    try {
      await api.resendInvitation(user.id);
      setMessage("تم إرسال دعوة جديدة وإلغاء الرابط السابق.");
    } catch (err) { setError(err.detail || "تعذر إعادة إرسال الدعوة."); }
  };

  return (
    <main className="main main--wide">
      <div className="page-heading">
        <div><p className="eyebrow">إدارة الوصول</p><h1>إدارة الحسابات</h1>
          <p className="muted">إنشاء الحسابات بالدعوات وإدارة المستخدمين داخل النطاق المصرح به.</p></div>
      </div>
      {error && <div className="notice notice--error" role="alert">{error}</div>}
      {message && <div className="notice notice--success" role="status">{message}</div>}

      <section className="card" style={{ padding: 22, marginBottom: 20 }}>
        <h2>دعوة مستخدم جديد</h2>
        <form className="form-grid" onSubmit={submit}>
          <div className="grid grid--2">
            <label>البريد الإلكتروني<input type="email" required value={form.email} onChange={(e) => update("email", e.target.value)} /></label>
            <label>الدور
              <select value={form.role_code} onChange={(e) => update("role_code", e.target.value)}>
                {roles.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}
              </select>
            </label>
            <label>الاسم الأول<input required maxLength={100} value={form.first_name} onChange={(e) => update("first_name", e.target.value)} /></label>
            <label>اسم العائلة<input required maxLength={100} value={form.last_name} onChange={(e) => update("last_name", e.target.value)} /></label>
            <label>رقم الهاتف<input maxLength={30} value={form.phone} onChange={(e) => update("phone", e.target.value)} /></label>
            <label>الجامعة
              <select required value={form.university_id} onChange={(e) => update("university_id", e.target.value)}>
                <option value="">اختر الجامعة</option>
                {universities.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
              </select>
            </label>
            <label>الكلية
              <select value={form.faculty_id} onChange={(e) => update("faculty_id", e.target.value)}>
                <option value="">اختر الكلية</option>
                {facultyOptions.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
              </select>
            </label>
            <label>القسم
              <select value={form.department_id} onChange={(e) => update("department_id", e.target.value)}>
                <option value="">اختر القسم</option>
                {departmentOptions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </label>
            <label>البرنامج
              <select value={form.program_id} onChange={(e) => update("program_id", e.target.value)}>
                <option value="">اختر البرنامج</option>
                {programOptions.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </label>
            {form.role_code === "student" && <label>كود الطالب<input required maxLength={50} value={form.student_code} onChange={(e) => update("student_code", e.target.value)} /></label>}
            {form.role_code === "faculty_member" && <label>الكود الوظيفي<input required maxLength={50} value={form.employee_code} onChange={(e) => update("employee_code", e.target.value)} /></label>}
          </div>
          <p className="muted">الطالب يحتاج برنامجًا وكود طالب، ورئيس القسم يحتاج قسمًا، وعضو هيئة التدريس يحتاج كلية وكودًا وظيفيًا.</p>
          <button className="btn" disabled={busy}>{busy ? "جارٍ الإرسال…" : "إنشاء الحساب وإرسال الدعوة"}</button>
        </form>
      </section>

      <section className="card" style={{ padding: 22 }}>
        <div className="section-heading"><h2>الحسابات</h2><button className="btn btn--ghost btn--small" onClick={load}>تحديث</button></div>
        {loading ? <p className="muted">جارٍ تحميل الحسابات…</p> : (
          <div className="table-wrap"><table className="data-table">
            <thead><tr><th>المستخدم</th><th>البريد</th><th>الأدوار</th><th>الحالة</th><th>إجراءات</th></tr></thead>
            <tbody>{users.map((u) => <tr key={u.id}>
              <td>{u.first_name} {u.last_name}</td><td>{u.email}</td>
              <td>{u.role_codes.join("، ")}</td>
              <td>{u.is_active ? "نشط" : "بانتظار التفعيل"}</td>
              <td className="actions">
                {!u.is_active && <button className="btn btn--small btn--ghost" onClick={() => resend(u)}>إعادة إرسال الدعوة</button>}
                <button className="btn btn--small btn--ghost" onClick={() => changeStatus(u)}>{u.is_active ? "تعطيل" : "تفعيل"}</button>
              </td>
            </tr>)}</tbody>
          </table></div>
        )}
      </section>
    </main>
  );
}
