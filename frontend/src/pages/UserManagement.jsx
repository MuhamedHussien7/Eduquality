
import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../AuthContext.jsx";

const emptyForm = {
  email: "",
  first_name: "",
  last_name: "",
  phone: "",
  role_code: "student",
  university_id: "",
  faculty_id: "",
  department_id: "",
  program_id: "",
  student_code: "",
  employee_code: "",
};

const FACULTY_SCOPED_ROLES = [
  "faculty_member",
  "dean",
  "vice_dean",
  "quality_officer",
];

function getErrorMessage(err, fallback) {
  const detail = err?.detail;

  if (typeof detail === "string") {
    return detail;
  }

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        const location = Array.isArray(item?.loc)
          ? item.loc.join(".")
          : "";

        return item?.msg
          ? `${location ? `${location}: ` : ""}${item.msg}`
          : "";
      })
      .filter(Boolean);

    return messages.join("، ") || fallback;
  }

  if (detail && typeof detail === "object") {
    return detail.msg || detail.message || fallback;
  }

  return err?.message || fallback;
}

function isAccessDenied(err) {
  return (
    err?.detail === "user_management_access_denied" ||
    err?.status === 403 ||
    err?.response?.status === 403
  );
}

export default function UserManagement() {
  const { user: currentUser } = useAuth();

  const isSuperAdmin =
    currentUser?.roles?.some((role) => role.code === "super_admin") ?? false;

  const [users, setUsers] = useState([]);
  const [roles, setRoles] = useState([]);
  const [universities, setUniversities] = useState([]);
  const [faculties, setFaculties] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [programs, setPrograms] = useState([]);
  const [officers, setOfficers] = useState([]);
  const [delegations, setDelegations] = useState([]);
  const [form, setForm] = useState(emptyForm);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [invitationUrl, setInvitationUrl] = useState("");
  const [accessDenied, setAccessDenied] = useState(false);

  const facultyOptions = useMemo(
    () =>
      faculties.filter(
        (f) =>
          !form.university_id ||
          String(f.university_id) === String(form.university_id)
      ),
    [faculties, form.university_id]
  );

  const departmentOptions = useMemo(
    () =>
      departments.filter(
        (d) =>
          !form.faculty_id ||
          String(d.faculty_id) === String(form.faculty_id)
      ),
    [departments, form.faculty_id]
  );

  const programOptions = useMemo(
    () =>
      programs.filter(
        (p) =>
          !form.department_id ||
          String(p.department_id) === String(form.department_id)
      ),
    [programs, form.department_id]
  );

  const load = async () => {
    setLoading(true);
    setError("");

    try {
      const [u, r, options] = await Promise.all([
        api.managedUsers(),
        api.managedRoles(),
        api.academicOptions(),
      ]);

      setUsers(u);
      setRoles(r);
      setUniversities(options.universities);
      setFaculties(options.faculties);
      setDepartments(options.departments);
      setPrograms(options.programs);

      if (isSuperAdmin) {
        const [qs, ds2] = await Promise.all([
          api.qualityOfficers(),
          api.delegations(),
        ]);

        setOfficers(qs);
        setDelegations(ds2);
      }

      setAccessDenied(false);
    } catch (err) {
      if (isAccessDenied(err)) {
        setAccessDenied(true);
        setError(
          "ليس لديك صلاحية إدارة الحسابات. قد يكون التفويض قد أُلغي أو لم يعد حسابك ضمن النطاق المصرح به."
        );
      } else {
        setError(
          getErrorMessage(
            err,
            "تعذر تحميل بيانات إدارة الحسابات."
          )
        );
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const update = (key, value) =>
    setForm((old) => {
      const next = { ...old, [key]: value };

      if (key === "university_id") {
        next.faculty_id = "";
        next.department_id = "";
        next.program_id = "";
      }

      if (key === "faculty_id") {
        next.department_id = "";
        next.program_id = "";
      }

      if (key === "department_id") {
        next.program_id = "";
      }

      if (key === "role_code") {
        next.student_code = "";
        next.employee_code = "";
      }

      return next;
    });

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");

    try {
      const payload = {
        ...form,
        university_id: Number(form.university_id),
        faculty_id: form.faculty_id ? Number(form.faculty_id) : null,
        department_id: form.department_id
          ? Number(form.department_id)
          : null,
        program_id: form.program_id ? Number(form.program_id) : null,
        phone: form.phone || null,
        student_code: form.student_code || null,
        employee_code: form.employee_code || null,
      };

      const created = await api.inviteUser(payload);

      setForm(emptyForm);

      if (created.invitation_url) {
        setInvitationUrl(created.invitation_url);
        setMessage(
          "تم إنشاء الدعوة. افتح الرابط التالي لإكمال تفعيل الحساب في وضع التطوير المحلي."
        );
      } else {
        setMessage(
          "تم إنشاء الحساب وإرسال دعوة التفعيل عبر البريد الإلكتروني."
        );
      }

      await load();
    } catch (err) {
      if (isAccessDenied(err)) {
        setAccessDenied(true);
        setError("ليس لديك صلاحية تنفيذ هذه العملية.");
      } else {
        setError(getErrorMessage(err, "تعذر إنشاء الدعوة."));
      }
    } finally {
      setBusy(false);
    }
  };

  const changeStatus = async (target) => {
    setError("");
    setMessage("");

    try {
      await api.setUserStatus(target.id, !target.is_active);
      await load();
    } catch (err) {
      if (isAccessDenied(err)) {
        setAccessDenied(true);
        setError("ليس لديك صلاحية تنفيذ هذه العملية.");
      } else {
        setError(getErrorMessage(err, "تعذر تحديث حالة الحساب."));
      }
    }
  };

  const resend = async (target) => {
    setError("");
    setMessage("");

    try {
      const result = await api.resendInvitation(target.id);

      if (result.invitation_url) {
        setInvitationUrl(result.invitation_url);
        setMessage("تم إنشاء رابط دعوة جديد وإلغاء الرابط السابق.");
      } else {
        setMessage("تم إرسال دعوة جديدة وإلغاء الرابط السابق.");
      }

      await load();
    } catch (err) {
      if (isAccessDenied(err)) {
        setAccessDenied(true);
        setError("ليس لديك صلاحية تنفيذ هذه العملية.");
      } else {
        setError(getErrorMessage(err, "تعذر إعادة إرسال الدعوة."));
      }
    }
  };

  const editBasic = async (target) => {
    const first_name = window.prompt("الاسم الأول", target.first_name);
    if (first_name === null) return;

    const last_name = window.prompt("اسم العائلة", target.last_name);
    if (last_name === null) return;

    const phone = window.prompt("رقم الهاتف", target.phone || "");
    if (phone === null) return;

    try {
      await api.updateUser(target.id, {
        first_name,
        last_name,
        phone: phone || null,
      });

      setMessage("تم تحديث بيانات المستخدم.");
      await load();
    } catch (err) {
      if (isAccessDenied(err)) {
        setAccessDenied(true);
        setError("ليس لديك صلاحية تنفيذ هذه العملية.");
      } else {
        setError(getErrorMessage(err, "تعذر تحديث بيانات المستخدم."));
      }
    }
  };

  const changeRole = async (target, role_code) => {
    setError("");
    setMessage("");

    if (!role_code) return;

    if (target.role_codes?.includes(role_code)) return;

    if ((target.roles?.length ?? 0) > 1) {
      setError(
        "لا يمكن تغيير الدور تلقائيًا لهذا الحساب لأنه مرتبط بأكثر من تعيين أكاديمي. يلزم مراجعة التعيينات أولًا."
      );
      return;
    }

    const current = target.roles?.[0] || {};

    let student_code = null;
    let employee_code = null;

    let university_id = current.university_id || null;
    let faculty_id = current.faculty_id || null;
    let department_id = current.department_id || null;
    let program_id = current.program_id || null;

    if (!university_id) {
      university_id =
        Number(window.prompt("أدخل رقم الجامعة المطلوبة") || 0) || null;

      if (!university_id) return;
    }

    if (role_code === "student") {
      if (!program_id) {
        program_id =
          Number(window.prompt("أدخل رقم البرنامج المطلوب") || 0) || null;
      }

      if (!program_id) return;

      student_code = window.prompt("أدخل كود الطالب");

      if (!student_code?.trim()) return;
      student_code = student_code.trim();
    }

    if (role_code === "dept_head" && !department_id) {
      department_id =
        Number(window.prompt("أدخل رقم القسم المطلوب") || 0) || null;

      if (!department_id) return;
    }

    if (FACULTY_SCOPED_ROLES.includes(role_code) && !faculty_id) {
      faculty_id =
        Number(window.prompt("أدخل رقم الكلية المطلوبة") || 0) || null;

      if (!faculty_id) return;
    }

    if (role_code === "faculty_member") {
      employee_code = window.prompt("أدخل الكود الوظيفي");

      if (!employee_code?.trim()) return;
      employee_code = employee_code.trim();
    }

    try {
      await api.updateUserRole(target.id, {
        role_code,
        university_id,
        faculty_id,
        department_id,
        program_id,
        student_code,
        employee_code,
      });

      setMessage("تم تحديث دور المستخدم.");
      await load();
    } catch (err) {
      if (isAccessDenied(err)) {
        setAccessDenied(true);
        setError("ليس لديك صلاحية تنفيذ هذه العملية.");
      } else {
        setError(getErrorMessage(err, "تعذر تغيير دور المستخدم."));
      }
    }
  };

  const grant = async (user_role_id) => {
    try {
      await api.grantDelegation(user_role_id);
      setMessage("تم منح صلاحية إدارة الحسابات.");
      await load();
    } catch (err) {
      if (isAccessDenied(err)) {
        setAccessDenied(true);
        setError("ليس لديك صلاحية تنفيذ هذه العملية.");
      } else {
        setError(getErrorMessage(err, "تعذر منح التفويض."));
      }
    }
  };

  const revoke = async (id) => {
    try {
      await api.revokeDelegation(id);
      setMessage("تم إلغاء التفويض مع الاحتفاظ بسجله.");
      await load();
    } catch (err) {
      if (isAccessDenied(err)) {
        setAccessDenied(true);
        setError("ليس لديك صلاحية تنفيذ هذه العملية.");
      } else {
        setError(getErrorMessage(err, "تعذر إلغاء التفويض."));
      }
    }
  };

  const activeByAssignment = new Map(
    delegations
      .filter((d) => d.is_active)
      .map((d) => [d.user_role_id, d])
  );

  if (accessDenied) {
    return (
      <main className="main main--wide">
        <div className="page-heading">
          <div>
            <p className="eyebrow">إدارة الوصول</p>
            <h1>إدارة الحسابات</h1>
            <p className="muted">
              الوصول إلى هذه الصفحة يتطلب صلاحية إدارة الحسابات.
            </p>
          </div>
        </div>

        <div className="notice notice--error" role="alert">
          <strong>غير مصرح بالوصول</strong>
          <p>
            ليس لديك صلاحية إدارة الحسابات.
            قد يكون التفويض قد أُلغي أو لم يعد حسابك ضمن النطاق المصرح به.
          </p>
        </div>

        <a href="/" className="btn btn--ghost">
          العودة إلى الصفحة الرئيسية
        </a>
      </main>
    );
  }

  return (
    <main className="main main--wide">
      <div className="page-heading">
        <div>
          <p className="eyebrow">إدارة الوصول</p>
          <h1>إدارة الحسابات</h1>
          <p className="muted">
            إنشاء الحسابات بالدعوات وإدارة المستخدمين داخل النطاق المصرح به.
          </p>
        </div>
      </div>

      {error && (
        <div className="notice notice--error" role="alert">
          {error}
        </div>
      )}

      {message && (
        <div className="notice notice--success" role="status">
          {message}
        </div>
      )}

      {invitationUrl && (
        <div className="notice notice--success" role="status">
          <strong>رابط دعوة التطوير المحلي</strong>
          <p>
            <a
              href={invitationUrl}
              target="_blank"
              rel="noopener noreferrer"
            >
              {invitationUrl}
            </a>
          </p>
          <button
            type="button"
            className="btn btn--small btn--ghost"
            onClick={() => navigator.clipboard.writeText(invitationUrl)}
          >
            نسخ رابط الدعوة
          </button>
        </div>
      )}

      {isSuperAdmin && (
        <section className="card" style={{ padding: 22, marginBottom: 20 }}>
          <h2>تفويض صلاحية إدارة الحسابات</h2>
          <p className="muted">
            يمنح Super Admin التفويض لمسؤول الجودة على مستوى كليته فقط.
            يمكن إلغاء التفويض في أي وقت مع الاحتفاظ بسجل التدقيق.
          </p>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>مسؤول الجودة</th>
                  <th>الجامعة</th>
                  <th>الكلية</th>
                  <th>التفويض</th>
                  <th>الإجراء</th>
                </tr>
              </thead>
              <tbody>
                {officers.map((officer) => {
                  const active = activeByAssignment.get(
                    officer.user_role_id
                  );
                  const faculty = faculties.find(
                    (f) => f.id === officer.faculty_id
                  );
                  const university = universities.find(
                    (u) => u.id === officer.university_id
                  );

                  return (
                    <tr key={officer.user_role_id}>
                      <td>
                        {officer.name}
                        <small>{officer.email}</small>
                      </td>
                      <td>{university?.name || officer.university_id}</td>
                      <td>{faculty?.name || officer.faculty_id}</td>
                      <td>{active ? "مفعل" : "غير مفعل"}</td>
                      <td>
                        {active ? (
                          <button
                            className="btn btn--small btn--danger"
                            onClick={() => revoke(active.id)}
                          >
                            إلغاء التفويض
                          </button>
                        ) : (
                          <button
                            className="btn btn--small"
                            onClick={() => grant(officer.user_role_id)}
                          >
                            منح التفويض
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <h3 style={{ marginTop: 22 }}>سجل التفويضات</h3>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>المستخدم</th>
                  <th>الحالة</th>
                  <th>تاريخ المنح</th>
                  <th>تاريخ الإلغاء</th>
                </tr>
              </thead>
              <tbody>
                {delegations.map((d) => (
                  <tr key={d.id}>
                    <td>
                      {d.name} <small>{d.email}</small>
                    </td>
                    <td>{d.is_active ? "مفعل" : "ملغى"}</td>
                    <td>{new Date(d.created_at).toLocaleString()}</td>
                    <td>
                      {d.revoked_at
                        ? new Date(d.revoked_at).toLocaleString()
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="card user-invite-card">
        <div className="user-invite-card__heading">
          <div>
            <p className="eyebrow">إدارة الوصول</p>
            <h2>دعوة مستخدم جديد</h2>
            <p className="muted">
              أدخل بيانات المستخدم وحدد دوره ونطاقه الأكاديمي لإرسال دعوة
              تفعيل آمنة.
            </p>
          </div>
        </div>

        <form className="form-grid user-invite-form" onSubmit={submit}>
          <div className="user-invite-grid">
            <label>
              الاسم الأول
              <input
                required
                maxLength={100}
                value={form.first_name}
                onChange={(e) => update("first_name", e.target.value)}
              />
            </label>

            <label>
              اسم العائلة
              <input
                required
                maxLength={100}
                value={form.last_name}
                onChange={(e) => update("last_name", e.target.value)}
              />
            </label>

            <label>
              البريد الإلكتروني
              <input
                type="email"
                required
                value={form.email}
                onChange={(e) => update("email", e.target.value)}
              />
            </label>

            <label>
              الدور
              <select
                value={form.role_code}
                onChange={(e) => update("role_code", e.target.value)}
              >
                {roles.map((r) => (
                  <option key={r.code} value={r.code}>
                    {r.name}
                  </option>
                ))}
              </select>
            </label>

            <label>
              رقم الهاتف
              <input
                maxLength={30}
                value={form.phone}
                onChange={(e) => update("phone", e.target.value)}
              />
            </label>

            <label>
              الجامعة
              <select
                required
                value={form.university_id}
                onChange={(e) => update("university_id", e.target.value)}
              >
                <option value="">اختر الجامعة</option>
                {universities.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.name}
                  </option>
                ))}
              </select>
            </label>

            <label>
              الكلية
              <select
                required={FACULTY_SCOPED_ROLES.includes(form.role_code)}
                value={form.faculty_id}
                onChange={(e) => update("faculty_id", e.target.value)}
              >
                <option value="">اختر الكلية</option>
                {facultyOptions.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            </label>

            <label>
              القسم
              <select
                required={form.role_code === "dept_head"}
                value={form.department_id}
                onChange={(e) => update("department_id", e.target.value)}
              >
                <option value="">اختر القسم</option>
                {departmentOptions.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>

            <label>
              البرنامج
              <select
                required={form.role_code === "student"}
                value={form.program_id}
                onChange={(e) => update("program_id", e.target.value)}
              >
                <option value="">اختر البرنامج</option>
                {programOptions.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>

            {form.role_code === "student" && (
              <label>
                كود الطالب
                <input
                  required
                  maxLength={50}
                  value={form.student_code}
                  onChange={(e) => update("student_code", e.target.value)}
                />
              </label>
            )}

            {form.role_code === "faculty_member" && (
              <label>
                الكود الوظيفي
                <input
                  required
                  maxLength={50}
                  value={form.employee_code}
                  onChange={(e) => update("employee_code", e.target.value)}
                />
              </label>
            )}
          </div>

          <p className="user-invite-hint">
            ملاحظة: تختلف البيانات الأكاديمية المطلوبة حسب الدور؛ الطالب
            يحتاج برنامجًا وكود طالب، ورئيس القسم يحتاج قسمًا، وعضو هيئة
            التدريس يحتاج كلية وكودًا وظيفيًا.
          </p>

          <div className="user-invite-actions">
            <button className="btn" disabled={busy}>
              {busy ? "جارٍ الإرسال…" : "إنشاء الحساب وإرسال الدعوة"}
            </button>
          </div>
        </form>
      </section>

      <section className="card" style={{ padding: 22 }}>
        <div className="section-heading">
          <h2>الحسابات</h2>
          <button
            className="btn btn--ghost btn--small"
            onClick={load}
          >
            تحديث
          </button>
        </div>

        {loading ? (
          <p className="muted">جارٍ تحميل الحسابات…</p>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>المستخدم</th>
                  <th>البريد</th>
                  <th>الأدوار</th>
                  <th>الحالة</th>
                  <th>إجراءات</th>
                </tr>
              </thead>

              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <td>
                      {u.first_name} {u.last_name}
                    </td>
                    <td>{u.email}</td>
                    <td>{u.role_codes.join("، ")}</td>
                    <td>
                      {u.is_active
                        ? "نشط"
                        : u.is_verified
                        ? "معطل"
                        : "بانتظار التفعيل"}
                    </td>

                    <td className="actions">
                      <button
                        className="btn btn--small btn--ghost"
                        disabled={u.id === currentUser?.id}
                        onClick={() => editBasic(u)}
                      >
                        تعديل البيانات
                      </button>

                      <select
                        aria-label="تغيير الدور"
                        defaultValue=""
                        disabled={u.id === currentUser?.id}
                        onChange={(e) => {
                          const value = e.target.value;
                          e.target.value = "";
                          changeRole(u, value);
                        }}
                      >
                        <option value="">تغيير الدور</option>
                        {roles.map((r) => (
                          <option key={r.code} value={r.code}>
                            {r.name}
                          </option>
                        ))}
                      </select>

                      {!u.is_active && !u.is_verified && (
                        <button
                          className="btn btn--small btn--ghost"
                          onClick={() => resend(u)}
                        >
                          إعادة إرسال الدعوة
                        </button>
                      )}

                      {!u.is_active && u.pending_invitation_id && (
                        <button
                          className="btn btn--small btn--danger"
                          onClick={async () => {
                            try {
                              await api.cancelInvitation(
                                u.id,
                                u.pending_invitation_id
                              );
                              setMessage("تم إلغاء الدعوة.");
                              await load();
                            } catch (err) {
                              if (isAccessDenied(err)) {
                                setAccessDenied(true);
                                setError("ليس لديك صلاحية تنفيذ هذه العملية.");
                              } else {
                                setError(
                                  getErrorMessage(err, "تعذر إلغاء الدعوة.")
                                );
                              }
                            }
                          }}
                        >
                          إلغاء الدعوة
                        </button>
                      )}

                      {(u.is_active || u.is_verified) && (
                        <button
                          className="btn btn--small btn--ghost"
                          disabled={u.id === currentUser?.id}
                          onClick={() => changeStatus(u)}
                        >
                          {u.is_active ? "تعطيل" : "إعادة تفعيل"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
