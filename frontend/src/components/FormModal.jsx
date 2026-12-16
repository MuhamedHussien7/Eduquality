import { useEffect, useRef, useState } from "react";
import { errorMessage } from "../errors.js";

/**
 * fields: [{ name, label, type: "text"|"number"|"date"|"checkbox"|"textarea", required, ltr }]
 * onSubmit(body) must return a promise; throw to show an error inside the form.
 */
export default function FormModal({ title, fields, initial = {}, onSubmit, onClose }) {
  const ref = useRef(null);
  const [values, setValues] = useState(() =>
    Object.fromEntries(fields.map((f) => [f.name, initial[f.name] ?? (f.type === "checkbox" ? false : "")]))
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    ref.current?.showModal();
  }, []);

  const set = (name, value) => setValues((v) => ({ ...v, [name]: value }));

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    const body = {};
    for (const f of fields) {
      let v = values[f.name];
      if (f.type === "number") v = v === "" ? null : Number(v);
      else if (typeof v === "string") v = v.trim();
      if (v === "" && !f.required) v = null;
      body[f.name] = v;
    }
    try {
      await onSubmit(body);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <dialog
      ref={ref}
      className="modal"
      onClose={onClose}
      onClick={(e) => e.target === ref.current && ref.current.close()}
    >
      <form onSubmit={submit} className="modal__body">
        <h2 className="modal__title">{title}</h2>
        {fields.map((f) =>
          f.type === "checkbox" ? (
            <label key={f.name} className="check">
              <input type="checkbox" checked={values[f.name]} onChange={(e) => set(f.name, e.target.checked)} />
              {f.label}
            </label>
          ) : (
            <div key={f.name} className="field">
              <label htmlFor={`f-${f.name}`}>{f.label}</label>
              {f.type === "textarea" ? (
                <textarea id={`f-${f.name}`} rows={3} value={values[f.name]} required={f.required}
                          onChange={(e) => set(f.name, e.target.value)} />
              ) : (
                <input id={`f-${f.name}`} type={f.type ?? "text"} required={f.required}
                       dir={f.ltr || f.type === "date" || f.type === "number" ? "ltr" : undefined}
                       value={values[f.name]} onChange={(e) => set(f.name, e.target.value)} />
              )}
            </div>
          )
        )}
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="modal__actions">
          <button type="button" className="btn btn--ghost" onClick={() => ref.current.close()}>إلغاء</button>
          <button type="submit" className="btn" disabled={busy}>{busy ? "جاري الحفظ…" : "حفظ"}</button>
        </div>
      </form>
    </dialog>
  );
}
