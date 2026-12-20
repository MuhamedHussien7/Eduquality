import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { resultsApi } from "../api.js";
import { useAuth } from "../AuthContext.jsx";
import { errorMessage } from "../errors.js";

const BAND = { low: "عدم رضا", satisfied: "راضي", excellent: "جودة عالية" };
const SENTIMENT = { positive: "إيجابي", negative: "سلبي", neutral: "محايد" };
const fmt = (v) => (v == null ? "—" : Number.isInteger(v) ? String(v) : v.toFixed(1));

function Band({ band, value }) {
  if (value == null) return <span className="muted">—</span>;
  return (
    <span className={`score score--${band}`} title={BAND[band]}>
      <bdi dir="ltr">{fmt(value)}%</bdi>
      <span className="score__label">{BAND[band]}</span>
    </span>
  );
}

function Distribution({ options }) {
  const label = options.map((o) => `${o.text}: ${o.pct}%`).join("، ");
  return (
    <div className="dist" role="img" aria-label={label}>
      <div className="dist__bar">
        {options.map((o, i) => (
          <span key={i} className={`dist__seg dist__seg--${i + 1}`} style={{ width: `${o.pct}%` }} title={`${o.text}: ${o.pct}%`} />
        ))}
      </div>
      <div className="dist__nums" dir="ltr">
        {options.map((o, i) => <span key={i}>{o.pct}</span>)}
      </div>
    </div>
  );
}

function OpenQuestion({ q }) {
  const [all, setAll] = useState(false);
  const shown = all ? q.comments : q.comments.slice(0, 8);
  return (
    <section className="open">
      <h3>{q.text} <span className="muted">{q.count} استجابة</span></h3>
      {q.themes.length > 0 && (
        <ul className="themes" aria-label="أبرز المحاور">
          {q.themes.map((t) => (
            <li key={t.label} className="theme">
              {t.label} <b>{t.count}</b>
              {t.negative > t.positive && <span className="dot dot--neg" title="أغلبها سلبي" />}
              {t.positive > t.negative && <span className="dot dot--pos" title="أغلبها إيجابي" />}
            </li>
          ))}
        </ul>
      )}
      {shown.length === 0 ? (
        <p className="muted">لا توجد تعليقات.</p>
      ) : (
        <ul className="comments">
          {shown.map((c, i) => (
            <li key={i}>
              <span>{c.text}</span>
              <span className={`tag tag--${c.sentiment}`}>{SENTIMENT[c.sentiment]}</span>
            </li>
          ))}
        </ul>
      )}
      {q.comments.length > 8 && !all && (
        <button type="button" className="link" onClick={() => setAll(true)}>عرض كل التعليقات ({q.comments.length})</button>
      )}
      {q.none_count > 0 && <p className="muted">إجابات «لا يوجد» أو «لا شيء»: {q.none_count}</p>}
    </section>
  );
}

export default function Results() {
  const { id } = useParams();
  const { can } = useAuth();
  const [data, setData] = useState(null);
  const [status, setStatus] = useState("loading");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    resultsApi.get(id).then((d) => { setData(d); setStatus("ready"); }).catch((e) => setStatus(e.status === 404 ? "missing" : "error"));
  }, [id]);

  const download = async () => {
    setBusy(true);
    setError("");
    try {
      await resultsApi.report(id);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (status === "loading") return <p className="center-note">جاري التحميل…</p>;
  if (status === "missing") return <p className="center-note">الاستبيان غير موجود.</p>;
  if (status === "error") return <p className="center-note">تعذر تحميل النتائج. حدّثي الصفحة.</p>;

  const d = data;
  return (
    <main className="main main--wide">
      <div className="toolbar">
        <div>
          <h1>نتائج: {d.course_name} {d.course_code && <code dir="ltr">{d.course_code}</code>}</h1>
          <p className="muted">{[d.semester, d.year].filter(Boolean).join(" — ")}</p>
        </div>
        <span className="actions">
          <Link to="/surveys" className="btn btn--ghost">رجوع</Link>
          {can("report.generate") && (
            <button type="button" className="btn" disabled={busy} onClick={download}>
              {busy ? "جاري إنشاء التقرير…" : "تنزيل التقرير (Word)"}
            </button>
          )}
        </span>
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}

      <div className="cards">
        <div className="card"><span className="card__label">الاستجابات</span><b className="card__value">{d.responses}</b><span className="muted">من {d.enrolled} مسجّل</span></div>
        <div className="card"><span className="card__label">نسبة الاستجابة</span><b className="card__value"><bdi dir="ltr">{d.response_rate == null ? "—" : `${fmt(d.response_rate)}%`}</bdi></b></div>
        <div className="card"><span className="card__label">المتوسط العام للرضا</span><Band band={d.overall_band} value={d.overall} /></div>
      </div>

      {d.responses === 0 ? (
        <p className="empty">لا توجد استجابات بعد. شاركي رابط الاستبيان مع الطلاب وارجعي لهذه الصفحة.</p>
      ) : (
        <>
          <section className="summary"><h2>ملخص</h2><p>{d.executive_summary}</p></section>

          <h2>الجزء الأول: الأسئلة محددة الإجابات</h2>
          {d.sections.map((s) => (
            <section key={s.title} className="rsection">
              <div className="rsection__head"><h3>{s.title}</h3><Band band={s.band} value={s.average} /></div>
              <ol className="qlist">
                {s.questions.map((q) => (
                  <li key={q.id} className="qrow" value={q.no}>
                    <div className="qrow__text">{q.text}</div>
                    <Distribution options={q.options} />
                    <Band band={q.band} value={q.satisfaction} />
                  </li>
                ))}
              </ol>
            </section>
          ))}
          <p className="muted legend">
            الأرقام تحت الشريط هي نسب الاختيارات بالترتيب: {d.sections[0]?.questions[0]?.options.map((o) => o.text).join(" ← ")}.
            نسبة الرضا = المتوسط ÷ 5. أقل من {d.thresholds.low_below}% عدم رضا، حتى {d.thresholds.excellent_from}% راضي، وأعلى من ذلك جودة عالية.
          </p>

          <h2>الجزء الثاني: الأسئلة المفتوحة</h2>
          {d.open_questions.map((q) => <OpenQuestion key={q.id} q={q} />)}
          <p className="muted legend">تحليل المحاور والمشاعر آلي (قواعد لغوية بسيطة) وقد لا يكون دقيقًا في كل تعليق؛ راجعي التعليقات بنفسك.</p>
        </>
      )}
    </main>
  );
}
