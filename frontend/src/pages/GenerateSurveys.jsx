import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { org, surveyApi } from "../api.js";
import { useAuth } from "../AuthContext.jsx";
import { errorMessage } from "../errors.js";

const DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"];
const STATUS_LABEL = { matched: "مطابق", manual: "يدوي", ambiguous: "يحتاج تأكيد", unmatched: "غير معروف" };
const toLocalInput = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

function FixRow({ entry, courses, onFix }) {
  const [value, setValue] = useState(
    entry.course ? `${entry.course.code} — ${entry.course.name}` : ""
  );
  const [section, setSection] = useState("");
  const [needSection, setNeedSection] = useState(false);
  const [error, setError] = useState("");

  const chosen = courses.find((c) => `${c.code} — ${c.name}` === value);
  const confirm = async () => {
    setError("");
    try {
      await onFix(entry.id, { course_id: chosen.id, section_code: section || null });
    } catch (e) {
      if (e.detail === "section_required") setNeedSection(true);
      setError(errorMessage(e));
    }
  };

  return (
    <li className="fixrow">
      <div className="fixrow__raw">
        <strong>{entry.raw_name || entry.raw_code}</strong>
        {entry.raw_name && entry.raw_code && <code dir="ltr">{entry.raw_code}</code>}
        {entry.raw_instructor && <span className="muted">{entry.raw_instructor}</span>}
        <span className={`chip chip--${entry.status}`}>{STATUS_LABEL[entry.status]}</span>
      </div>
      <div className="fixrow__pick">
        <input list="courses-list" value={value} placeholder="ابحثي عن المقرر…" aria-label="المقرر الصحيح"
               onChange={(e) => setValue(e.target.value)} />
        {needSection && (
          <input dir="ltr" className="fixrow__section" placeholder="الشعبة" aria-label="الشعبة"
                 value={section} onChange={(e) => setSection(e.target.value)} />
        )}
        <button type="button" className="btn btn--small" disabled={!chosen} onClick={confirm}>تأكيد</button>
      </div>
      {error && <p className="form-error">{error}</p>}
    </li>
  );
}

export default function GenerateSurveys() {
  const { user } = useAuth();
  const universityId = user.roles[0]?.university_id;
  const isSuperAdmin = user.roles.some((role) => role.code === "super_admin");
  const facultyIds = user.roles
    .filter((role) => role.code === "quality_officer" && role.faculty_id != null)
    .map((role) => role.faculty_id);
  const facultyScopeKey = facultyIds.join(",");

  const [semesters, setSemesters] = useState([]);
  const [programs, setPrograms] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [courses, setCourses] = useState([]);

  const [file, setFile] = useState(null);
  const [form, setForm] = useState({ semester_id: "", program_id: "", level: "" });
  const [schedule, setSchedule] = useState(null);
  const [gen, setGen] = useState(() => {
    const now = new Date();
    return { template_id: "", open_at: toLocalInput(now), close_at: toLocalInput(new Date(now.getTime() + 14 * 86400000)) };
  });
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const assignedFaculties = new Set(facultyIds);
    Promise.all([
      org.years.list({ university_id: universityId }),
      org.semesters.list(),
      org.programs.list(),
      org.departments.list(),
      surveyApi.templates(),
      surveyApi.courses(),
    ]).then(([years, sems, progs, departments, tpls, crs]) => {
        const yearName = Object.fromEntries(years.map((y) => [y.id, y.name]));
        const current = years.find((y) => y.is_current);
        setSemesters(sems.filter((s) => yearName[s.academic_year_id]).map((s) => ({ id: s.id, label: `${yearName[s.academic_year_id]} — ${s.name}`, current: current?.id === s.academic_year_id })));
        const allowedDepartmentIds = new Set(
          departments
            .filter((department) => isSuperAdmin || assignedFaculties.has(department.faculty_id))
            .map((department) => department.id)
        );
        setPrograms(isSuperAdmin ? progs : progs.filter((program) => allowedDepartmentIds.has(program.department_id)));
        setTemplates(tpls);
        setCourses(crs);
        setGen((g) => ({ ...g, template_id: tpls[0]?.id ?? "" }));
      })
      .catch((e) => setError(errorMessage(e)));
  }, [universityId, isSuperAdmin, facultyScopeKey]);

  const review = useMemo(() => schedule?.entries.filter((e) => e.status === "ambiguous" || e.status === "unmatched") ?? [], [schedule]);
  const good = useMemo(() => schedule?.entries.filter((e) => e.status === "matched" || e.status === "manual") ?? [], [schedule]);
  const surveyCount = useMemo(() => new Set(good.map((e) => `${e.course.code}|${e.section_code}`)).size, [good]);

  const upload = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setSchedule(await surveyApi.uploadSchedule(file, form));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const fix = async (entryId, body) => {
    await surveyApi.fixEntry(entryId, body);
    setSchedule(await surveyApi.schedule(schedule.id));
  };

  const generate = async () => {
    setBusy(true);
    setError("");
    try {
      setResult(
        await surveyApi.generate(schedule.id, {
          template_id: Number(gen.template_id),
          open_at: gen.open_at ? new Date(gen.open_at).toISOString() : null,
          close_at: gen.close_at ? new Date(gen.close_at).toISOString() : null,
        })
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="main main--wide">
      <div className="toolbar">
        <h1>توليد استبيانات من الجدول الدراسي</h1>
        <Link to="/surveys" className="btn btn--ghost">رجوع للاستبيانات</Link>
      </div>
      <p className="lead">ارفعي الجدول، راجعي مطابقة المواد، ثم اضغطي توليد، وسيُنشأ استبيان لكل مادة بنفس قالب الأسئلة.</p>

      <section className="step">
        <h2>1. الجدول الدراسي</h2>
        <form onSubmit={upload} className="grid-form">
          <div className="field">
            <label htmlFor="g-sem">الفصل الدراسي *</label>
            <select id="g-sem" required value={form.semester_id} onChange={(e) => setForm({ ...form, semester_id: e.target.value })}>
              <option value="">اختاري…</option>
              {semesters.map((s) => <option key={s.id} value={s.id}>{s.label}{s.current ? " (الحالي)" : ""}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="g-prog">البرنامج {isSuperAdmin ? "(اختياري)" : "*"}</label>
            <select id="g-prog" required={!isSuperAdmin} value={form.program_id} onChange={(e) => setForm({ ...form, program_id: e.target.value })}>
              <option value="">—</option>
              {programs.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="g-level">المستوى (اختياري)</label>
            <input id="g-level" type="number" dir="ltr" min="1" max="10" value={form.level} onChange={(e) => setForm({ ...form, level: e.target.value })} />
          </div>
          <div className="field field--wide">
            <label htmlFor="g-file">ملف الجدول (Excel) *</label>
            <input id="g-file" type="file" accept=".xlsx" onChange={(e) => setFile(e.target.files[0] ?? null)} />
            <span className="muted">أعمدة مطلوبة: كود المقرر أو اسم المقرر. اختيارية: المحاضر، اليوم، من، إلى، القاعة، الشعبة.</span>
          </div>
          <div className="step__actions">
            <button type="submit" className="btn" disabled={!file || !form.semester_id || (!isSuperAdmin && !form.program_id) || busy}>{busy && !schedule ? "جاري القراءة…" : "رفع وقراءة الجدول"}</button>
          </div>
        </form>
        {error && <p className="form-error" role="alert">{error}</p>}
      </section>

      {schedule && (
        <section className="step">
          <h2>2. مراجعة المطابقة</h2>
          <p className="sheet__counts">
            <span>الصفوف: <b>{schedule.total}</b></span>
            <span>مطابق: <b>{schedule.counts.matched}</b></span>
            <span className={schedule.counts.ambiguous ? "bad" : ""}>يحتاج تأكيد: <b>{schedule.counts.ambiguous}</b></span>
            <span className={schedule.counts.unmatched ? "bad" : ""}>غير معروف: <b>{schedule.counts.unmatched}</b></span>
          </p>
          <datalist id="courses-list">
            {courses.map((c) => <option key={c.id} value={`${c.code} — ${c.name}`} />)}
          </datalist>

          {review.length > 0 && (
            <>
              <p className="banner banner--bad">
                {review.length} صف لم يُطابق تلقائيًا. اختاري المقرر الصحيح، أو تجاهليه وسيُستبعد من التوليد.
              </p>
              <ul className="fixrows">
                {review.map((e) => <FixRow key={e.id} entry={e} courses={courses} onFix={fix} />)}
              </ul>
            </>
          )}

          <details>
            <summary>الصفوف المطابقة ({good.length})</summary>
            <ul className="matched">
              {good.map((e) => (
                <li key={e.id}>
                  <span>{e.course.name} <code dir="ltr">{e.course.code}</code></span>
                  <span className="muted">
                    {[e.raw_instructor, e.day_of_week != null && DAYS[e.day_of_week], e.room].filter(Boolean).join(" • ")}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        </section>
      )}

      {schedule && (
        <section className="step">
          <h2>3. التوليد</h2>
          <p className="muted">سيُنشأ <b>{surveyCount}</b> استبيان (واحد لكل مادة). المواد التي لها استبيان بنفس القالب في هذا الفصل تُتخطى تلقائيًا.</p>
          <div className="grid-form">
            <div className="field">
              <label htmlFor="g-tpl">قالب الاستبانة</label>
              <select id="g-tpl" value={gen.template_id} onChange={(e) => setGen({ ...gen, template_id: e.target.value })}>
                {templates.map((t) => <option key={t.id} value={t.id}>{t.name} ({t.question_count} سؤال)</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="g-open">يفتح في</label>
              <input id="g-open" type="datetime-local" dir="ltr" value={gen.open_at} onChange={(e) => setGen({ ...gen, open_at: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="g-close">يغلق في</label>
              <input id="g-close" type="datetime-local" dir="ltr" value={gen.close_at} onChange={(e) => setGen({ ...gen, close_at: e.target.value })} />
            </div>
          </div>
          <div className="step__actions">
            <button type="button" className="btn" disabled={busy || !gen.template_id || surveyCount === 0 || Boolean(result)} onClick={generate}>
              {busy ? "جاري التوليد…" : "توليد الاستبيانات"}
            </button>
          </div>

          {result && (
            <div className="banner banner--ok" aria-live="polite">
              تم إنشاء <b>{result.created}</b> استبيان
              {result.skipped_existing > 0 && <> • تم تخطي <b>{result.skipped_existing}</b> (موجود بالفعل)</>}
              {result.entries_not_ready > 0 && <> • استُبعد <b>{result.entries_not_ready}</b> صف غير مطابق</>}
              . <Link to="/surveys">اذهبي لقائمة الاستبيانات لنسخ الروابط ←</Link>
            </div>
          )}
        </section>
      )}
    </main>
  );
}
