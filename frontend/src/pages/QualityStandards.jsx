import { useCallback, useEffect, useMemo, useState } from "react";
import { api, qualityApi } from "../api.js";
import { useAuth } from "../AuthContext.jsx";
import FormModal from "../components/FormModal.jsx";
import { errorMessage } from "../errors.js";

const CONFIG = {
  framework: { label: "إطار جودة", resource: qualityApi.frameworks, fields: [
    { name: "name", label: "اسم الإطار", required: true },
    { name: "version", label: "الإصدار" },
    { name: "description", label: "الوصف", type: "textarea" },
    { name: "is_active", label: "نشط", type: "checkbox" },
  ] },
  standard: { label: "معيار", resource: qualityApi.standards, fields: [
    { name: "code", label: "كود المعيار", required: true, ltr: true },
    { name: "name", label: "اسم المعيار", required: true },
    { name: "description", label: "الوصف", type: "textarea" },
  ] },
  criterion: { label: "عنصر معيار", resource: qualityApi.criteria, fields: [
    { name: "code", label: "الكود", required: true, ltr: true },
    { name: "name", label: "اسم العنصر", required: true },
    { name: "weight", label: "الوزن (اختياري)", type: "number" },
    { name: "description", label: "الوصف", type: "textarea" },
  ] },
  kpi: { label: "مؤشر أداء", resource: qualityApi.kpis, fields: [
    { name: "name", label: "اسم المؤشر", required: true },
    { name: "formula", label: "معادلة الحساب", type: "textarea" },
    { name: "unit", label: "وحدة القياس" },
    { name: "target_value", label: "القيمة المستهدفة (اختياري)", type: "number" },
    { name: "measurement_frequency", label: "دورية القياس" },
    { name: "description", label: "الوصف", type: "textarea" },
  ] },
};

function ItemActions({ editable, onAdd, onEdit, onDelete, addLabel }) {
  if (!editable) return null;
  return <span className="actions">
    {onAdd && <button className="btn btn--small" type="button" onClick={onAdd}>+ {addLabel}</button>}
    <button className="btn btn--small btn--ghost" type="button" onClick={onEdit}>تعديل</button>
    <button className="btn btn--small btn--danger" type="button" onClick={onDelete}>حذف</button>
  </span>;
}

export default function QualityStandards() {
  const { user, can } = useAuth();
  const editable = can("framework.manage");
  const universityId = user.roles.find((r) => r.university_id)?.university_id;
  const [universities, setUniversities] = useState([]);
  const [frameworks, setFrameworks] = useState([]);
  const [standards, setStandards] = useState([]);
  const [criteria, setCriteria] = useState([]);
  const [kpis, setKpis] = useState([]);
  const [selected, setSelected] = useState({ framework: "", standard: "", criterion: "" });
  const [modal, setModal] = useState(null);
  const [status, setStatus] = useState("loading");
  const [notice, setNotice] = useState("");
  const [noticeType, setNoticeType] = useState("error");
  const [importFile, setImportFile] = useState(null);
  const [importPreview, setImportPreview] = useState(null);
  const [importBusy, setImportBusy] = useState(false);
  const [kpiImportFile, setKpiImportFile] = useState(null);
  const [kpiImportPreview, setKpiImportPreview] = useState(null);
  const [kpiImportBusy, setKpiImportBusy] = useState(false);
  const [standardSearch, setStandardSearch] = useState("");
  const [criteriaSearch, setCriteriaSearch] = useState("");

  const activeFramework = frameworks.find((x) => x.id === Number(selected.framework));
  const visibleStandards = useMemo(() => standards.filter((x) => x.framework_id === Number(selected.framework)), [standards, selected.framework]);
  const visibleCriteria = useMemo(() => criteria.filter((x) => x.standard_id === Number(selected.standard)), [criteria, selected.standard]);
  const visibleKpis = useMemo(() => kpis.filter((x) => x.criteria_id === Number(selected.criterion)), [kpis, selected.criterion]);
  const filteredStandards = useMemo(() => visibleStandards.filter((x) => `${x.code} ${x.name}`.toLowerCase().includes(standardSearch.trim().toLowerCase())), [visibleStandards, standardSearch]);
  const filteredCriteria = useMemo(() => visibleCriteria.filter((x) => `${x.code} ${x.name}`.toLowerCase().includes(criteriaSearch.trim().toLowerCase())), [visibleCriteria, criteriaSearch]);

  const load = useCallback(async () => {
    setStatus("loading");
    try {
      const [uni, fw, st, cr, kp] = await Promise.all([
        api.universities(),
        qualityApi.frameworks.list(universityId ? { university_id: universityId } : undefined),
        qualityApi.standards.list(), qualityApi.criteria.list(), qualityApi.kpis.list(),
      ]);
      setUniversities(uni);
      setFrameworks(fw); setStandards(st); setCriteria(cr); setKpis(kp);
      setSelected((old) => {
        const f = fw.some((x) => x.id === Number(old.framework)) ? old.framework : String(fw[0]?.id ?? "");
        const stForF = st.filter((x) => x.framework_id === Number(f));
        const s = stForF.some((x) => x.id === Number(old.standard)) ? old.standard : String(stForF[0]?.id ?? "");
        const crForS = cr.filter((x) => x.standard_id === Number(s));
        const c = crForS.some((x) => x.id === Number(old.criterion)) ? old.criterion : String(crForS[0]?.id ?? "");
        return { framework: f, standard: s, criterion: c };
      });
      setStatus("ready");
    } catch {
      setStatus("error");
    }
  }, [universityId]);

  useEffect(() => { load(); }, [load]);

  const open = (type, item, parentId) => setModal({ type, item, parentId });
  const save = async (body) => {
    const { type, item, parentId } = modal;
    const cfg = CONFIG[type];
    const parentKey = { framework: "university_id", standard: "framework_id", criterion: "standard_id", kpi: "criteria_id" }[type];
    if (item) await cfg.resource.update(item.id, body);
    else await cfg.resource.create({ ...body, [parentKey]: parentId });
    setModal(null); setNotice(""); await load();
  };

  const previewCriteriaFile = async () => {
    if (!importFile || !selected.standard) return;
    setImportBusy(true); setNotice(""); setImportPreview(null);
    try { setImportPreview(await qualityApi.criteriaImportPreview(Number(selected.standard), importFile)); }
    catch (err) { setNotice(errorMessage(err)); }
    finally { setImportBusy(false); }
  };


  const previewKpiFile = async () => {
    if (!kpiImportFile || !selected.standard) return;
    setKpiImportBusy(true); setNotice(""); setKpiImportPreview(null);
    try { setKpiImportPreview(await qualityApi.kpiImportPreview(Number(selected.standard), kpiImportFile)); }
    catch (err) { setNotice(errorMessage(err)); }
    finally { setKpiImportBusy(false); }
  };

  const commitKpiFile = async () => {
    if (!kpiImportFile || !selected.standard || !kpiImportPreview?.can_commit) return;
    if (!window.confirm("سيتم إضافة " + kpiImportPreview.total + " مؤشر أداء إلى عناصر المعيار المحدد. هل تريد المتابعة؟")) return;
    setKpiImportBusy(true); setNotice(""); setNoticeType("error");
    try {
      const result = await qualityApi.kpiImportCommit(Number(selected.standard), kpiImportFile);
      setNotice(result.message || "اكتملت عملية استيراد المؤشرات.");
      if (!result.committed) {
        setNoticeType("error");
        setKpiImportPreview({ total: result.total, valid: 0, can_commit: false, rows: [], errors: result.errors || [] });
        return;
      }
      setNoticeType("success");
      setKpiImportPreview(null); setKpiImportFile(null);
      await load();
    } catch (err) { setNoticeType("error"); setNotice(errorMessage(err)); }
    finally { setKpiImportBusy(false); }
  };

  const commitCriteriaFile = async () => {
    if (!importFile || !selected.standard || !importPreview?.can_commit) return;
    if (!window.confirm(`سيتم إضافة ${importPreview.total} عنصرًا إلى المعيار المحدد. هل تريد المتابعة؟`)) return;
    setImportBusy(true); setNotice("");
    try {
      const result = await qualityApi.criteriaImportCommit(Number(selected.standard), importFile);
      setNotice(result.message || "اكتملت عملية الاستيراد.");
      if (!result.committed) {
        setImportPreview({ total: result.total, valid: 0, can_commit: false, rows: [], errors: result.errors || [] });
        return;
      }
      setImportPreview(null); setImportFile(null);
      await load();
    } catch (err) { setNotice(errorMessage(err)); }
    finally { setImportBusy(false); }
  };

  const remove = async (type, item) => {
    if (!window.confirm(`حذف ${CONFIG[type].label} «${item.name}»؟`)) return;
    try { await CONFIG[type].resource.remove(item.id); setNotice(""); await load(); }
    catch (err) { setNotice(errorMessage(err)); }
  };

  if (status === "loading") return <p className="center-note">جاري تحميل معايير الجودة…</p>;
  if (status === "error") return <main className="main"><p className="form-error">تعذر تحميل بيانات الجودة. تأكد من تشغيل الخادم ثم أعد المحاولة.</p><button className="btn" onClick={load}>إعادة المحاولة</button></main>;

  const frameworkUniversityId = universityId ?? universities[0]?.id;
  return <main className="main main--wide">
    <div className="toolbar">
      <div><h1>إدارة معايير الجودة</h1><p className="lead">إدارة أطر الجودة والمعايير وعناصرها ومؤشرات الأداء المرتبطة بها.</p></div>
      {editable && <button className="btn" type="button" disabled={!frameworkUniversityId} onClick={() => open("framework", null, frameworkUniversityId)}>+ إطار جودة جديد</button>}
    </div>
    {!editable && <p className="banner">وضع العرض فقط. صلاحية framework.manage مطلوبة لإضافة البيانات أو تعديلها.</p>}
    <section className="quality-overview" aria-label="ملخص بيانات الجودة">
      <article className="quality-overview__card"><span className="quality-overview__icon">▦</span><div><strong>{frameworks.length}</strong><small>أطر الجودة</small></div></article>
      <article className="quality-overview__card"><span className="quality-overview__icon quality-overview__icon--blue">▤</span><div><strong>{standards.length}</strong><small>المعايير</small></div></article>
      <article className="quality-overview__card"><span className="quality-overview__icon quality-overview__icon--teal">◇</span><div><strong>{criteria.length}</strong><small>عناصر المعايير</small></div></article>
      <article className="quality-overview__card"><span className="quality-overview__icon quality-overview__icon--violet">⌁</span><div><strong>{kpis.length}</strong><small>مؤشرات الأداء</small></div></article>
    </section>
    {notice && <p className={noticeType === "success" ? "notice notice--success" : "form-error"} role="alert">{noticeType === "success" && <span className="notice__check" aria-hidden="true">✓</span>}{notice}</p>}
    {frameworks.length === 0 ? <section className="step"><h2>لا توجد أطر جودة بعد</h2><p>ابدأ بإضافة إطار جودة، ثم أضف المعايير وعناصرها ومؤشرات الأداء. لم تتم إضافة أي معايير أو مؤشرات افتراضية.</p></section> : <>
      <section className="quality-panel">
        <div className="quality-panel__head"><h2>1. أطر الجودة</h2><span className="chip">{frameworks.length} إطار</span></div>
        <div className="quality-cards">{frameworks.map((f) => <article key={f.id} className={`quality-card ${Number(selected.framework) === f.id ? "quality-card--active" : ""}`}>
          <button type="button" className="quality-card__select" onClick={() => { setSelected({ framework: String(f.id), standard: "", criterion: "" }); setImportFile(null); setImportPreview(null); setKpiImportFile(null); setKpiImportPreview(null); }}>
            <strong>{f.name}</strong><small>{f.version || "بدون إصدار"} · {f.is_active ? "نشط" : "غير نشط"}</small>
          </button>
          <ItemActions editable={editable} onEdit={() => open("framework", f)} onDelete={() => remove("framework", f)} />
        </article>)}</div>
      </section>
      {activeFramework && <section className="quality-panel">
        <div className="quality-panel__head"><h2>2. المعايير</h2><span className="chip">{visibleStandards.length} معيار</span><ItemActions editable={editable} addLabel="إضافة معيار" onAdd={() => open("standard", null, activeFramework.id)} /></div>
        <div className="quality-search"><span aria-hidden="true">⌕</span><input type="search" value={standardSearch} onChange={(event) => setStandardSearch(event.target.value)} placeholder="ابحث باسم المعيار أو الكود…" aria-label="البحث في المعايير" /></div>
        {filteredStandards.length === 0 ? <p className="empty">{visibleStandards.length === 0 ? "لا توجد معايير ضمن هذا الإطار." : "لا توجد نتائج مطابقة للبحث."}</p> : <div className="quality-list">{filteredStandards.map((s) => <article key={s.id} className={`quality-row ${Number(selected.standard) === s.id ? "quality-row--active" : ""}`}>
          <button type="button" className="quality-row__select" onClick={() => { setSelected((v) => ({ ...v, standard: String(s.id), criterion: "" })); setImportFile(null); setImportPreview(null); }}><code dir="ltr">{s.code}</code><strong>{s.name}</strong></button>
          <ItemActions editable={editable} onEdit={() => open("standard", s)} onDelete={() => remove("standard", s)} />
        </article>)}</div>}
      </section>}
      {selected.standard && <section className="quality-panel">
        <div className="quality-panel__head"><h2>3. عناصر المعيار</h2><span className="chip">{visibleCriteria.length} عنصر</span><ItemActions editable={editable} addLabel="إضافة عنصر" onAdd={() => open("criterion", null, Number(selected.standard))} /></div>
        <div className="quality-search"><span aria-hidden="true">⌕</span><input type="search" value={criteriaSearch} onChange={(event) => setCriteriaSearch(event.target.value)} placeholder="ابحث باسم العنصر أو الكود…" aria-label="البحث في عناصر المعيار" /></div>
        {editable && <div className="step" style={{ marginBottom: 16 }}>
          <h3>استيراد عناصر من Excel</h3>
          <p>ارفع ملف XLSX يحتوي على الأعمدة Code وName، ويمكن إضافة Description وWeight اختياريًا. الخلايا الفارغة للوزن ستظل فارغة.</p>
          <div className="actions" style={{ flexWrap: "wrap", alignItems: "center" }}>
            <button className="btn btn--ghost" type="button" onClick={() => qualityApi.criteriaImportTemplate(Number(selected.standard))}>تحميل قالب Excel</button>
            <input type="file" accept=".xlsx" onChange={(event) => { setImportFile(event.target.files?.[0] ?? null); setImportPreview(null); }} />
            <button className="btn" type="button" disabled={!importFile || importBusy} onClick={previewCriteriaFile}>{importBusy ? "جارٍ الفحص…" : "معاينة الملف"}</button>
          </div>
          {importPreview && <div style={{ marginTop: 12 }}>
            <p><strong>عدد الصفوف:</strong> {importPreview.total} · <strong>صالحة:</strong> {importPreview.valid} · <strong>الأخطاء:</strong> {importPreview.errors.length}</p>
            {importPreview.errors.length > 0 && <div className="form-error" role="alert"><strong>يجب تصحيح الأخطاء قبل الحفظ:</strong><ul>{importPreview.errors.map((error, index) => <li key={index}>صف {error.row || "—"} ({error.code || "بدون كود"}): {error.errors.join("، ")}</li>)}</ul></div>}
            {importPreview.rows.length > 0 && <div className="table-wrap"><table><thead><tr><th>الكود</th><th>اسم العنصر</th><th>الوصف</th><th>الوزن</th></tr></thead><tbody>{importPreview.rows.slice(0, 12).map((row) => <tr key={`${row.row}-${row.code}`}><td dir="ltr">{row.code}</td><td>{row.name}</td><td>{row.description || "—"}</td><td>{row.weight ?? "—"}</td></tr>)}</tbody></table>{importPreview.rows.length > 12 && <small>يتم عرض أول 12 صفًا فقط في المعاينة.</small>}</div>}
            <button className="btn" type="button" disabled={!importPreview.can_commit || importBusy} onClick={commitCriteriaFile}>اعتماد الاستيراد وحفظ العناصر</button>
          </div>}
        </div>}
        {filteredCriteria.length === 0 ? <p className="empty">{visibleCriteria.length === 0 ? "لا توجد عناصر لهذا المعيار." : "لا توجد نتائج مطابقة للبحث."}</p> : <div className="quality-list">{filteredCriteria.map((c) => <article key={c.id} className={`quality-row ${Number(selected.criterion) === c.id ? "quality-row--active" : ""}`}>
          <button type="button" className="quality-row__select" onClick={() => setSelected((v) => ({ ...v, criterion: String(c.id) }))}><code dir="ltr">{c.code}</code><strong>{c.name}</strong>{c.weight != null && <small>الوزن: {c.weight}</small>}</button>
          <ItemActions editable={editable} onEdit={() => open("criterion", c)} onDelete={() => remove("criterion", c)} />
        </article>)}</div>}
      </section>}
      {selected.criterion && <section className="quality-panel">
        <div className="quality-panel__head"><h2>4. مؤشرات الأداء (KPIs)</h2><span className="chip">{visibleKpis.length} مؤشر</span><ItemActions editable={editable} addLabel="إضافة مؤشر" onAdd={() => open("kpi", null, Number(selected.criterion))} /></div>
        {editable && <>
        <h3>استيراد مؤشرات الأداء من Excel</h3>
        <p>حمّل القالب الخاص بالمعيار المحدد. استخدم كود العنصر من ورقة Criteria Reference، ويمكن إضافة أكثر من مؤشر للعنصر نفسه. المعاينة لا تحفظ أي بيانات.</p>
        <div className="actions" style={{ flexWrap: "wrap", alignItems: "center" }}>
          <button className="btn btn--ghost" type="button" onClick={() => qualityApi.kpiImportTemplate(Number(selected.standard))}>تحميل قالب مؤشرات الأداء</button>
          <input type="file" accept=".xlsx" onChange={(event) => { setKpiImportFile(event.target.files?.[0] ?? null); setKpiImportPreview(null); }} />
          <button className="btn" type="button" disabled={!kpiImportFile || kpiImportBusy} onClick={previewKpiFile}>{kpiImportBusy ? "جارٍ الفحص…" : "معاينة المؤشرات"}</button>
        </div>
        {kpiImportPreview && <div style={{ marginTop: 12 }}>
          <p><strong>عدد المؤشرات:</strong> {kpiImportPreview.total} · <strong>صالحة:</strong> {kpiImportPreview.valid} · <strong>الأخطاء:</strong> {kpiImportPreview.errors.length}</p>
          {kpiImportPreview.errors.length > 0 && <div className="form-error" role="alert"><strong>يجب تصحيح الأخطاء قبل الحفظ:</strong><ul>{kpiImportPreview.errors.map((error, index) => <li key={index}>صف {error.row || "—"} ({error.criteria_code || "بدون كود"} – {error.name || "بدون اسم"}): {error.errors.join("، ")}</li>)}</ul></div>}
          {kpiImportPreview.rows.length > 0 && <div className="table-wrap"><table><thead><tr><th>كود العنصر</th><th>اسم العنصر</th><th>اسم المؤشر</th><th>الوحدة</th><th>المستهدف</th><th>الدورية</th></tr></thead><tbody>{kpiImportPreview.rows.slice(0, 12).map((row) => <tr key={row.row}><td dir="ltr">{row.criteria_code}</td><td>{row.criteria_name || "—"}</td><td>{row.name}</td><td>{row.unit || "—"}</td><td>{row.target_value ?? "—"}</td><td>{row.measurement_frequency || "—"}</td></tr>)}</tbody></table>{kpiImportPreview.rows.length > 12 && <small>يتم عرض أول 12 صفًا فقط في المعاينة.</small>}</div>}
          <button className="btn" type="button" disabled={!kpiImportPreview.can_commit || kpiImportBusy} onClick={commitKpiFile}>اعتماد الاستيراد وحفظ المؤشرات</button>
        </div>}
        </>}
        {visibleKpis.length === 0 ? <p className="empty">لا توجد مؤشرات أداء مرتبطة بهذا العنصر.</p> : <div className="quality-list">{visibleKpis.map((k) => <article key={k.id} className="quality-kpi">
          <div><strong>{k.name}</strong><p>{k.description || "لا يوجد وصف"}</p><small>{[k.formula && `المعادلة: ${k.formula}`, k.target_value != null && `المستهدف: ${k.target_value} ${k.unit || ""}`, k.measurement_frequency && `الدورية: ${k.measurement_frequency}`].filter(Boolean).join(" · ")}</small></div>
          <ItemActions editable={editable} onEdit={() => open("kpi", k)} onDelete={() => remove("kpi", k)} />
        </article>)}</div>}
      </section>}
    </>}
    {modal && <FormModal title={`${modal.item ? "تعديل" : "إضافة"} ${CONFIG[modal.type].label}`} fields={CONFIG[modal.type].fields} initial={modal.item ?? (modal.type === "framework" ? { is_active: true } : {})} onSubmit={save} onClose={() => setModal(null)} />}
  </main>;
}
