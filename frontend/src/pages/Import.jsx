import { useRef, useState } from "react";
import { importApi } from "../api.js";
import { errorMessage } from "../errors.js";

const SHOW_ERRORS = 10;

function SheetCard({ sheet }) {
  const [all, setAll] = useState(false);
  if (!sheet.found) {
    return (
      <li className="sheet sheet--skip">
        <strong>{sheet.label}</strong>
        <span className="muted">لم يتم العثور على هذه الورقة، تم تخطيها.</span>
      </li>
    );
  }
  const bad = sheet.error_count > 0;
  const errors = all ? sheet.errors : sheet.errors.slice(0, SHOW_ERRORS);
  return (
    <li className={`sheet ${bad ? "sheet--bad" : "sheet--ok"}`}>
      <div className="sheet__head">
        <strong>{sheet.label}</strong>
        <span className="muted">{sheet.rows} صف</span>
      </div>
      <p className="sheet__counts">
        <span>جديد: <b>{sheet.created}</b></span>
        <span>تحديث: <b>{sheet.updated}</b></span>
        <span>بدون تغيير: <b>{sheet.unchanged}</b></span>
        <span className={bad ? "bad" : ""}>أخطاء: <b>{sheet.error_count}</b></span>
      </p>
      {sheet.notes.map((n) => <p key={n} className="muted sheet__note">{n}</p>)}
      {bad && (
        <ul className="errors">
          {errors.map((e, i) => (
            <li key={i}><b>صف {e.row}:</b> {e.message}</li>
          ))}
          {!all && sheet.errors.length > SHOW_ERRORS && (
            <li>
              <button type="button" className="link" onClick={() => setAll(true)}>
                عرض كل الأخطاء ({sheet.errors.length})
              </button>
            </li>
          )}
          {all && sheet.error_count > sheet.errors.length && (
            <li className="muted">يوجد {sheet.error_count - sheet.errors.length} خطأ آخر لم يُعرض. صححي ما ظهر وأعيدي الفحص.</li>
          )}
        </ul>
      )}
    </li>
  );
}

export default function Import() {
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const reset = () => {
    setFile(null);
    setReport(null);
    setError("");
    if (inputRef.current) inputRef.current.value = "";
  };

  const run = async (action) => {
    setBusy(true);
    setError("");
    try {
      setReport(await importApi[action](file));
    } catch (err) {
      setReport(null);
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const onPick = (e) => {
    setFile(e.target.files[0] ?? null);
    setReport(null);
    setError("");
  };

  return (
    <main className="main main--wide">
      <h1>استيراد البيانات</h1>
      <p className="lead">
        استيراد المواد والطلاب والشعب والتسجيلات من ملف Excel. النظام يفحص الملف أولًا ويعرض لك النتيجة،
        ولا يحفظ شيئًا إلا بعد تأكيدك.
      </p>

      <section className="step">
        <h2>1. نزّلي الملف النموذجي</h2>
        <p className="muted">فيه أمثلة وتعليمات وورقة بأكواد الكليات والأقسام والبرامج والفصول الموجودة عندك.</p>
        <button type="button" className="btn btn--ghost" onClick={() => importApi.template().catch((e) => setError(errorMessage(e)))}>
          تنزيل الملف النموذجي
        </button>
      </section>

      <section className="step">
        <h2>2. ارفعي ملفك للفحص</h2>
        <input ref={inputRef} type="file" accept=".xlsx" onChange={onPick} aria-label="اختيار ملف Excel" />
        <div className="step__actions">
          <button type="button" className="btn" disabled={!file || busy} onClick={() => run("preview")}>
            {busy && !report ? "جاري الفحص…" : "فحص الملف"}
          </button>
        </div>
        {busy && <p className="muted">الملفات الكبيرة (آلاف الصفوف) قد تستغرق نصف دقيقة. لا تغلقي الصفحة.</p>}
        {error && <p className="form-error" role="alert">{error}</p>}
      </section>

      {report && (
        <section className="step" aria-live="polite">
          <h2>3. نتيجة الفحص</h2>
          {report.committed ? (
            <p className="banner banner--ok">تم الاستيراد بنجاح. ✓</p>
          ) : report.ok ? (
            <p className="banner banner--ok">الملف سليم ولم يُحفظ شيء بعد. راجعي الأرقام ثم أكّدي الاستيراد.</p>
          ) : !report.found_any ? (
            <p className="banner banner--bad">
              لم أجد أي ورقة معروفة في الملف. أسماء الأوراق المقبولة: المواد، الطلاب، الشعب، التسجيلات.
            </p>
          ) : (
            <p className="banner banner--bad">فيه أخطاء، ولم يتم حفظ أي شيء. صححي الملف وارفعيه مرة ثانية.</p>
          )}

          <ul className="sheets">
            {report.sheets.map((s) => <SheetCard key={s.sheet} sheet={s} />)}
          </ul>

          <div className="step__actions">
            {report.ok && !report.committed && (
              <button type="button" className="btn" disabled={busy} onClick={() => run("commit")}>
                {busy ? "جاري الاستيراد…" : "تأكيد الاستيراد"}
              </button>
            )}
            <button type="button" className="btn btn--ghost" onClick={reset}>
              {report.committed ? "استيراد ملف آخر" : "إلغاء"}
            </button>
          </div>
        </section>
      )}
    </main>
  );
}
