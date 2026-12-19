import { useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { publicApi } from "../api.js";
import { errorMessage } from "../errors.js";

const makeToken = () =>
  globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;

function clientToken(token) {
  const key = `eduquality_ct_${token}`;
  try {
    let v = localStorage.getItem(key);
    if (!v) localStorage.setItem(key, (v = makeToken()));
    return v;
  } catch {
    return makeToken(); // private mode: duplicate protection is weaker, but the survey still works
  }
}

const doneKey = (token) => `eduquality_done_${token}`;
const wasDone = (token) => {
  try {
    return localStorage.getItem(doneKey(token)) === "1";
  } catch {
    return false;
  }
};

// Paragraphs are separated by a blank line; **text** is shown in bold.
function Intro({ text }) {
  return text.split(/\n{2,}/).map((para, i) => (
    <p key={i} className="lead">
      {para.split(/\*\*(.+?)\*\*/g).map((part, j) => (j % 2 ? <strong key={j}>{part}</strong> : part))}
    </p>
  ));
}

function Shell({ children }) {
  return (
    <div className="survey-page">
      <div className="survey-page__brand">EduQuality AI</div>
      {children}
    </div>
  );
}

export default function PublicSurvey() {
  const { token } = useParams();
  const [survey, setSurvey] = useState(null);
  const [state, setState] = useState(wasDone(token) ? "done" : "loading"); // loading|form|done|missing|error
  const [answers, setAnswers] = useState({}); // question id -> { option_id } | { text }
  const [error, setError] = useState("");
  const [showMissing, setShowMissing] = useState(false);
  const [busy, setBusy] = useState(false);
  const firstMissing = useRef(null);

  useEffect(() => {
    if (state === "done") return;
    publicApi
      .get(token)
      .then((s) => {
        setSurvey(s);
        setState("form");
      })
      .catch((e) => setState(e.status === 404 ? "missing" : "error"));
  }, [token]);

  const questions = useMemo(() => survey?.sections.flatMap((s) => s.questions) ?? [], [survey]);
  const isAnswered = (q) => {
    const a = answers[q.id];
    return q.options.length ? a?.option_id != null : Boolean(a?.text?.trim());
  };
  const required = questions.filter((q) => q.required);
  const remaining = required.filter((q) => !isAnswered(q));

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (remaining.length) {
      setShowMissing(true);
      firstMissing.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    setBusy(true);
    const body = {
      client_token: clientToken(token),
      answers: questions
        .filter(isAnswered)
        .map((q) => ({ question_id: q.id, ...(q.options.length ? { option_id: answers[q.id].option_id } : { text: answers[q.id].text.trim() }) })),
    };
    try {
      await publicApi.submit(token, body);
      try { localStorage.setItem(doneKey(token), "1"); } catch { /* ignore */ }
      setState("done");
    } catch (err) {
      if (err.detail === "already_submitted") {
        try { localStorage.setItem(doneKey(token), "1"); } catch { /* ignore */ }
        setState("done");
      } else {
        setError(errorMessage(err));
        if (err.detail === "not_open") setState("error");
      }
    } finally {
      setBusy(false);
    }
  };

  if (state === "loading") return <Shell><p className="muted">جاري التحميل…</p></Shell>;
  if (state === "missing") return <Shell><h1>الرابط غير صحيح</h1><p className="lead">تأكد من نسخ الرابط كاملًا.</p></Shell>;
  if (state === "error") return <Shell><h1>تعذر فتح الاستبيان</h1><p className="lead">{error || "حاول مرة أخرى بعد قليل."}</p></Shell>;
  if (state === "done")
    return (
      <Shell>
        <h1>شكرًا لك!</h1>
        <p className="lead">تم تسجيل ردك. ردك مجهول الهوية ويساعدنا على تطوير المقررات.</p>
      </Shell>
    );

  if (survey.status !== "open") {
    const msg = {
      scheduled: survey.open_at ? `سيُفتح هذا الاستبيان في ${new Date(survey.open_at).toLocaleString("ar-EG")}.` : "لم يُفتح هذا الاستبيان بعد.",
      closed: "انتهى موعد هذا الاستبيان ولم يعد يستقبل ردودًا.",
      draft: "هذا الاستبيان غير متاح حاليًا.",
    }[survey.status];
    return <Shell><h1>{survey.title}</h1><p className="lead">{msg}</p></Shell>;
  }

  let markedFirst = false;
  return (
    <Shell>
      <h1>{survey.title}</h1>
      {survey.description && <Intro text={survey.description} />}
      <form onSubmit={submit} noValidate>
        {survey.sections.map((sec, i) => (
          <section key={i} className="survey-section">
            {sec.title && <h2>{sec.title}</h2>}
            {sec.questions.map((q) => {
              const missing = showMissing && q.required && !isAnswered(q);
              const ref = missing && !markedFirst ? ((markedFirst = true), firstMissing) : null;
              return (
                <fieldset key={q.id} ref={ref} className={`question ${missing ? "question--missing" : ""}`}>
                  <legend>
                    {q.text} {q.required && <span className="req" title="مطلوب">*</span>}
                  </legend>
                  {q.options.length ? (
                    <div className="options" role="radiogroup">
                      {q.options.map((o) => (
                        <label key={o.id} className={`option ${answers[q.id]?.option_id === o.id ? "option--on" : ""}`}>
                          <input type="radio" name={`q${q.id}`} checked={answers[q.id]?.option_id === o.id}
                                 onChange={() => setAnswers((a) => ({ ...a, [q.id]: { option_id: o.id } }))} />
                          <span>{o.text}</span>
                        </label>
                      ))}
                    </div>
                  ) : (
                    <textarea rows={3} maxLength={2000} aria-label={q.text} value={answers[q.id]?.text ?? ""}
                              onChange={(e) => setAnswers((a) => ({ ...a, [q.id]: { text: e.target.value } }))} />
                  )}
                  {missing && <p className="form-error">هذا السؤال مطلوب.</p>}
                </fieldset>
              );
            })}
          </section>
        ))}

        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="survey-footer">
          <span className="muted">
            {remaining.length ? `متبقي ${remaining.length} من الأسئلة المطلوبة` : "جاهز للإرسال"}
          </span>
          <button type="submit" className="btn" disabled={busy}>{busy ? "جاري الإرسال…" : "إرسال"}</button>
        </div>
      </form>
    </Shell>
  );
}
