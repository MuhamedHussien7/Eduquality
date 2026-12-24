import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { org, surveyApi } from "../api.js";
import { useAuth } from "../AuthContext.jsx";
import { errorMessage } from "../errors.js";

const STATUS = { open: "مفتوح", scheduled: "مجدول", closed: "مغلق", draft: "مسودة" };
const publicUrl = (token) => `${window.location.origin}/s/${token}`;

export default function Surveys() {
  const { user, can } = useAuth();
  const canManage = can("survey.generate");
  const universityId = user.roles[0]?.university_id;

  const [items, setItems] = useState([]);
  const [semesters, setSemesters] = useState([]);
  const [semesterId, setSemesterId] = useState("");
  const [status, setStatus] = useState("loading");
  const [notice, setNotice] = useState("");
  const [copied, setCopied] = useState(null);

  const load = useCallback(async () => {
    try {
      setItems(await surveyApi.list(semesterId ? { semester_id: semesterId } : undefined));
      setStatus("ready");
    } catch {
      setStatus("error");
    }
  }, [semesterId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    Promise.all([org.years.list({ university_id: universityId }), org.semesters.list()])
      .then(([years, sems]) => {
        const yearName = Object.fromEntries(years.map((y) => [y.id, y.name]));
        setSemesters(sems.filter((s) => yearName[s.academic_year_id]).map((s) => ({ id: s.id, label: `${yearName[s.academic_year_id]} — ${s.name}` })));
      })
      .catch(() => {});
  }, [universityId]);

  const totals = useMemo(
    () => ({ surveys: items.length, responses: items.reduce((n, s) => n + s.response_count, 0) }),
    [items]
  );

  const copy = async (s) => {
    const url = publicUrl(s.public_token);
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      window.prompt("انسخي الرابط:", url);
    }
    setCopied(s.id);
    setTimeout(() => setCopied(null), 2000);
  };

  const act = async (fn) => {
    try {
      await fn();
      setNotice("");
      await load();
    } catch (e) {
      setNotice(errorMessage(e));
    }
  };

  const toggle = (s) =>
    act(() =>
      s.effective_status === "open"
        ? surveyApi.patch(s.id, { status: "closed" })
        : surveyApi.patch(s.id, { status: "open", ...(s.close_at && new Date(s.close_at) < new Date() ? { close_at: null } : {}) })
    );

  const remove = (s) => {
    if (!window.confirm(`حذف استبيان "${s.course_name ?? s.title}"؟`)) return;
    act(() => surveyApi.remove(s.id));
  };

  return (
    <main className="main main--wide">
      <div className="toolbar">
        <h1>الاستبيانات</h1>
        {canManage && <Link to="/surveys/new" className="btn">+ توليد استبيانات من جدول</Link>}
      </div>

      <div className="filters">
        <label htmlFor="sem">الفصل الدراسي</label>
        <select id="sem" value={semesterId} onChange={(e) => setSemesterId(e.target.value)}>
          <option value="">كل الفصول</option>
          {semesters.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
        </select>
        {status === "ready" && <span className="muted">{totals.surveys} استبيان • {totals.responses} رد</span>}
      </div>
      {notice && <p className="form-error" role="alert">{notice}</p>}

      {status === "loading" && <p className="center-note">جاري التحميل…</p>}
      {status === "error" && <p className="center-note">تعذر تحميل البيانات. حدّثي الصفحة.</p>}
      {status === "ready" && items.length === 0 && (
        <p className="empty">لا توجد استبيانات بعد. {canManage ? "ابدئي بتوليد استبيانات من الجدول الدراسي." : ""}</p>
      )}

      <ul className="tree">
        {items.map((s) => {
          const pct = s.response_rate ?? 0;
          return (
            <li key={s.id} className="node survey-card">
              <div className="node__row">
                <div className="node__title">
                  <strong>{s.course_name ?? s.title}</strong>
                  {s.course_code && <code dir="ltr">{s.course_code}</code>}
                  <span className={`chip chip--${s.effective_status}`}>{STATUS[s.effective_status]}</span>
                </div>
              </div>
              <div className="progress" aria-label={`نسبة الاستجابة ${pct}%`}>
                <div className="progress__bar" style={{ width: `${Math.min(pct, 100)}%` }} />
              </div>
              <p className="survey-card__stats">
                <b>{s.response_count}</b> رد من <b>{s.enrolled_count}</b> مسجّل
                {s.response_rate != null && <span className="muted"> (<bdi dir="ltr">{s.response_rate}%</bdi>)</span>}
                {s.enrolled_count === 0 && <span className="muted"> — لا يوجد طلاب مسجلون في هذه المادة بعد</span>}
              </p>
              <span className="actions">
                <button type="button" className="btn btn--small" onClick={() => copy(s)}>
                  {copied === s.id ? "تم النسخ ✓" : "نسخ الرابط"}
                </button>
                <Link className="btn btn--small" to={`/surveys/${s.id}/results`}>النتائج</Link>
                <a className="survey-public-link" href={publicUrl(s.public_token)} target="_blank" rel="noreferrer">
                  فتح الصفحة
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M14 4h6v6" />
                    <path d="M20 4 10 14" />
                    <path d="M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5" />
                  </svg>
                </a>
                {canManage && (
                  <>
                    <button type="button" className={`btn btn--small btn--ghost survey-status-toggle${s.effective_status === "open" ? " survey-status-toggle--close" : ""}`} onClick={() => toggle(s)}>
                      {s.effective_status === "open" ? "إغلاق" : "فتح"}
                    </button>
                    {s.response_count === 0 && (
                      <button type="button" className="btn btn--small btn--danger" onClick={() => remove(s)}>حذف</button>
                    )}
                  </>
                )}
              </span>
            </li>
          );
        })}
      </ul>
    </main>
  );
}
