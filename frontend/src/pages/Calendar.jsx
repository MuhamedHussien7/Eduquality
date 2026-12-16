import { useCallback, useEffect, useMemo, useState } from "react";
import { org } from "../api.js";
import { useAuth } from "../AuthContext.jsx";
import FormModal from "../components/FormModal.jsx";
import { errorMessage } from "../errors.js";

const YEAR_FIELDS = [
  { name: "name", label: "اسم العام (مثال: 2025/2026)", required: true, ltr: true },
  { name: "start_date", label: "تاريخ البداية", type: "date", required: true },
  { name: "end_date", label: "تاريخ النهاية", type: "date", required: true },
  { name: "is_current", label: "هذا هو العام الدراسي الحالي", type: "checkbox" },
];
const SEMESTER_FIELDS = [
  { name: "name", label: "اسم الفصل (مثال: الفصل الأول)", required: true },
  { name: "start_date", label: "تاريخ البداية", type: "date", required: true },
  { name: "end_date", label: "تاريخ النهاية", type: "date", required: true },
];

const fmt = (d) => new Date(d).toLocaleDateString("ar-EG", { year: "numeric", month: "short", day: "numeric" });

export default function Calendar() {
  const { user, can } = useAuth();
  const universityId = user.roles[0]?.university_id;
  const canEdit = can("org.manage");

  const [years, setYears] = useState([]);
  const [semesters, setSemesters] = useState([]);
  const [status, setStatus] = useState("loading");
  const [modal, setModal] = useState(null); // { kind: "year"|"semester", item?, yearId? }
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      const [y, s] = await Promise.all([org.years.list({ university_id: universityId }), org.semesters.list()]);
      setYears([...y].sort((a, b) => b.start_date.localeCompare(a.start_date)));
      setSemesters(s);
      setStatus("ready");
    } catch {
      setStatus("error");
    }
  }, [universityId]);

  useEffect(() => {
    load();
  }, [load]);

  const byYear = useMemo(
    () => semesters.reduce((acc, s) => ((acc[s.academic_year_id] ??= []).push(s), acc), {}),
    [semesters]
  );

  const save = async (body) => {
    const { kind, item, yearId } = modal;
    if (kind === "year") {
      if (item) await org.years.update(item.id, body);
      else await org.years.create({ ...body, university_id: universityId });
    } else if (item) await org.semesters.update(item.id, body);
    else await org.semesters.create({ ...body, academic_year_id: yearId });
    setModal(null);
    setNotice("");
    await load();
  };

  const remove = async (kind, item) => {
    if (!window.confirm(`حذف "${item.name}"؟`)) return;
    try {
      await (kind === "year" ? org.years : org.semesters).remove(item.id);
      setNotice("");
      await load();
    } catch (err) {
      setNotice(errorMessage(err));
    }
  };

  if (status === "loading") return <p className="center-note">جاري التحميل…</p>;
  if (status === "error") return <p className="center-note">تعذر تحميل البيانات. حدّثي الصفحة.</p>;

  return (
    <main className="main main--wide">
      <div className="toolbar">
        <h1>التقويم الدراسي</h1>
        {canEdit && (
          <button type="button" className="btn" onClick={() => setModal({ kind: "year" })}>+ عام دراسي جديد</button>
        )}
      </div>
      {!canEdit && <p className="lead">عرض فقط. تعديل التقويم متاح لمدير النظام.</p>}
      {notice && <p className="form-error" role="alert">{notice}</p>}

      {years.length === 0 ? (
        <p className="empty">لا توجد أعوام دراسية. {canEdit ? "ابدئي بإضافة عام دراسي ثم فصوله." : ""}</p>
      ) : (
        <ul className="tree">
          {years.map((y) => (
            <li key={y.id} className="node">
              <div className="node__row">
                <div className="node__title">
                  <strong dir="ltr">{y.name}</strong>
                  {y.is_current && <span className="chip chip--accent">الحالي</span>}
                  <span className="muted">{fmt(y.start_date)} – {fmt(y.end_date)}</span>
                </div>
                {canEdit && (
                  <span className="actions">
                    <button type="button" className="btn btn--small" onClick={() => setModal({ kind: "semester", yearId: y.id })}>+ فصل</button>
                    <button type="button" className="btn btn--small btn--ghost" onClick={() => setModal({ kind: "year", item: y })}>تعديل</button>
                    <button type="button" className="btn btn--small btn--danger" onClick={() => remove("year", y)}>حذف</button>
                  </span>
                )}
              </div>
              <ul className="tree tree--nested">
                {(byYear[y.id] ?? []).map((s) => (
                  <li key={s.id} className="node node--leaf">
                    <div className="node__row">
                      <div className="node__title">
                        {s.name}
                        <span className="muted">{fmt(s.start_date)} – {fmt(s.end_date)}</span>
                      </div>
                      {canEdit && (
                        <span className="actions">
                          <button type="button" className="btn btn--small btn--ghost" onClick={() => setModal({ kind: "semester", item: s, yearId: y.id })}>تعديل</button>
                          <button type="button" className="btn btn--small btn--danger" onClick={() => remove("semester", s)}>حذف</button>
                        </span>
                      )}
                    </div>
                  </li>
                ))}
                {(byYear[y.id] ?? []).length === 0 && <li className="muted node--leaf">لا توجد فصول.</li>}
              </ul>
            </li>
          ))}
        </ul>
      )}

      {modal && (
        <FormModal
          title={`${modal.item ? "تعديل" : "إضافة"} ${modal.kind === "year" ? "عام دراسي" : "فصل دراسي"}`}
          fields={modal.kind === "year" ? YEAR_FIELDS : SEMESTER_FIELDS}
          initial={modal.item ?? {}}
          onSubmit={save}
          onClose={() => setModal(null)}
        />
      )}
    </main>
  );
}
