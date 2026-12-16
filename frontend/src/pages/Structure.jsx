import { useCallback, useEffect, useMemo, useState } from "react";
import { org } from "../api.js";
import { useAuth } from "../AuthContext.jsx";
import FormModal from "../components/FormModal.jsx";
import { errorMessage } from "../errors.js";

const TYPES = {
  faculty: {
    label: "كلية", resource: org.faculties, parentKey: "university_id",
    fields: [
      { name: "name", label: "اسم الكلية", required: true },
      { name: "code", label: "الكود", required: true, ltr: true },
      { name: "description", label: "وصف", type: "textarea" },
    ],
  },
  department: {
    label: "قسم", resource: org.departments, parentKey: "faculty_id",
    fields: [
      { name: "name", label: "اسم القسم", required: true },
      { name: "code", label: "الكود", required: true, ltr: true },
      { name: "description", label: "وصف", type: "textarea" },
    ],
  },
  program: {
    label: "برنامج", resource: org.programs, parentKey: "department_id",
    fields: [
      { name: "name", label: "اسم البرنامج", required: true },
      { name: "code", label: "الكود", required: true, ltr: true },
      { name: "degree_type", label: "الدرجة العلمية (مثال: بكالوريوس)" },
      { name: "duration_years", label: "مدة الدراسة بالسنوات", type: "number" },
    ],
  },
};

function Actions({ canEdit, onEdit, onDelete, onAdd, addLabel }) {
  if (!canEdit) return null;
  return (
    <span className="actions">
      {onAdd && <button type="button" className="btn btn--small" onClick={onAdd}>+ {addLabel}</button>}
      <button type="button" className="btn btn--small btn--ghost" onClick={onEdit}>تعديل</button>
      <button type="button" className="btn btn--small btn--danger" onClick={onDelete}>حذف</button>
    </span>
  );
}

export default function Structure() {
  const { user, can } = useAuth();
  const universityId = user.roles[0]?.university_id;
  const canEdit = can("org.manage");

  const [data, setData] = useState({ faculties: [], departments: [], programs: [] });
  const [status, setStatus] = useState("loading");
  const [modal, setModal] = useState(null); // { type, item?, parentId }
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      const [faculties, departments, programs] = await Promise.all([
        org.faculties.list({ university_id: universityId }),
        org.departments.list(),
        org.programs.list(),
      ]);
      setData({ faculties, departments, programs });
      setStatus("ready");
    } catch {
      setStatus("error");
    }
  }, [universityId]);

  useEffect(() => {
    load();
  }, [load]);

  const deptsByFaculty = useMemo(() => group(data.departments, "faculty_id"), [data]);
  const progsByDept = useMemo(() => group(data.programs, "department_id"), [data]);

  const save = async (body) => {
    const { type, item, parentId } = modal;
    const cfg = TYPES[type];
    if (item) await cfg.resource.update(item.id, body);
    else await cfg.resource.create({ ...body, [cfg.parentKey]: parentId });
    setModal(null);
    setNotice("");
    await load();
  };

  const remove = async (type, item) => {
    if (!window.confirm(`حذف ${TYPES[type].label} "${item.name}"؟`)) return;
    try {
      await TYPES[type].resource.remove(item.id);
      setNotice("");
      await load();
    } catch (err) {
      setNotice(errorMessage(err));
    }
  };

  const open = (type, parentId, item) => setModal({ type, parentId, item });

  if (status === "loading") return <p className="center-note">جاري التحميل…</p>;
  if (status === "error") return <p className="center-note">تعذر تحميل البيانات. حدّثي الصفحة.</p>;

  return (
    <main className="main main--wide">
      <div className="toolbar">
        <h1>الهيكل الأكاديمي</h1>
        {canEdit && (
          <button type="button" className="btn" onClick={() => open("faculty", universityId)}>+ كلية جديدة</button>
        )}
      </div>
      {!canEdit && <p className="lead">عرض فقط. تعديل الهيكل متاح لمدير النظام.</p>}
      {notice && <p className="form-error" role="alert">{notice}</p>}

      {data.faculties.length === 0 ? (
        <p className="empty">لا توجد كليات بعد. {canEdit ? "ابدئي بإضافة كلية." : ""}</p>
      ) : (
        <ul className="tree">
          {data.faculties.map((f) => (
            <li key={f.id} className="node">
              <div className="node__row">
                <div className="node__title">
                  <strong>{f.name}</strong> <code dir="ltr">{f.code}</code>
                </div>
                <Actions canEdit={canEdit} addLabel="قسم"
                         onAdd={() => open("department", f.id)}
                         onEdit={() => open("faculty", universityId, f)}
                         onDelete={() => remove("faculty", f)} />
              </div>
              <ul className="tree tree--nested">
                {(deptsByFaculty[f.id] ?? []).map((d) => (
                  <li key={d.id} className="node">
                    <div className="node__row">
                      <div className="node__title">
                        {d.name} <code dir="ltr">{d.code}</code>
                      </div>
                      <Actions canEdit={canEdit} addLabel="برنامج"
                               onAdd={() => open("program", d.id)}
                               onEdit={() => open("department", f.id, d)}
                               onDelete={() => remove("department", d)} />
                    </div>
                    <ul className="tree tree--nested">
                      {(progsByDept[d.id] ?? []).map((p) => (
                        <li key={p.id} className="node node--leaf">
                          <div className="node__row">
                            <div className="node__title">
                              {p.name} <code dir="ltr">{p.code}</code>
                              <span className="muted">
                                {[p.degree_type, p.duration_years && `${p.duration_years} سنوات`].filter(Boolean).join(" • ")}
                              </span>
                            </div>
                            <Actions canEdit={canEdit}
                                     onEdit={() => open("program", d.id, p)}
                                     onDelete={() => remove("program", p)} />
                          </div>
                        </li>
                      ))}
                    </ul>
                  </li>
                ))}
                {(deptsByFaculty[f.id] ?? []).length === 0 && <li className="muted node--leaf">لا توجد أقسام.</li>}
              </ul>
            </li>
          ))}
        </ul>
      )}

      {modal && (
        <FormModal
          title={`${modal.item ? "تعديل" : "إضافة"} ${TYPES[modal.type].label}`}
          fields={TYPES[modal.type].fields}
          initial={modal.item ?? {}}
          onSubmit={save}
          onClose={() => setModal(null)}
        />
      )}
    </main>
  );
}

function group(rows, key) {
  return rows.reduce((acc, r) => ((acc[r[key]] ??= []).push(r), acc), {});
}
