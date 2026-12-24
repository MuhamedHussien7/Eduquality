
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, qualityApi, surveyApi } from "../api.js";
import { useAuth } from "../AuthContext.jsx";
import { roleLabel } from "../roleLabels.js";

const STATUS = {
  open: "مفتوح",
  scheduled: "مجدول",
  closed: "مغلق",
  draft: "مسودة",
};

function Metric({ label, value, hint, icon, tone = "" }) {
  return (
    <article className={`dash-metric ${tone}`}>
      <div className="dash-metric__top">
        <span className="dash-metric__icon" aria-hidden="true">{icon}</span>
        <span className="dash-metric__hint">{hint}</span>
      </div>
      <strong className="dash-metric__value">{value ?? "—"}</strong>
      <span className="dash-metric__label">{label}</span>
    </article>
  );
}

function SystemStatus({ health, loading }) {
  const apiOk = health?.status === "ok";
  const dbOk = apiOk && health.database === "up";

  const items = [
    {
      label: "خدمة التطبيق",
      ok: apiOk,
      detail: apiOk
        ? "الخادم يستجيب للطلبات"
        : loading
          ? "جارٍ التحقق من الاتصال"
          : "تعذر الاتصال بالخادم",
    },
    {
      label: "قاعدة البيانات",
      ok: dbOk,
      detail: dbOk
        ? "الاتصال بقاعدة البيانات نشط"
        : loading
          ? "جارٍ التحقق من قاعدة البيانات"
          : "الاتصال غير متاح",
    },
  ];

  return (
    <section className="dash-panel">
      <div className="dash-panel__head">
        <div>
          <span className="dash-eyebrow">SYSTEM MONITOR</span>
          <h2>حالة النظام</h2>
        </div>
        <span className={`dash-live ${loading ? "is-loading" : apiOk && dbOk ? "is-ok" : "is-error"}`}>
          <i />
          {loading
            ? "جارٍ الفحص"
            : apiOk && dbOk
              ? "يعمل بشكل طبيعي"
              : "يحتاج إلى مراجعة"}
        </span>
      </div>

      <div className="dash-status-list">
        {items.map((item) => (
          <div className="dash-status" key={item.label}>
            <span className={`dash-status__dot ${loading ? "is-loading" : item.ok ? "is-ok" : "is-error"}`} />
            <div>
              <strong>{item.label}</strong>
              <small>{item.detail}</small>
            </div>
            <span className="dash-status__value">
              {loading ? "…" : item.ok ? "متصل" : "غير متصل"}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}

function QuickLink({ to, icon, title, description }) {
  return (
    <Link to={to} className="dash-shortcut">
      <span className="dash-shortcut__icon" aria-hidden="true">{icon}</span>
      <span className="dash-shortcut__copy">
        <strong>{title}</strong>
        <small>{description}</small>
      </span>
      <span className="dash-shortcut__arrow" aria-hidden="true">←</span>
    </Link>
  );
}

export default function Dashboard() {
  const { user, can } = useAuth();

  const [data, setData] = useState({
    loading: true,
    health: null,
    frameworks: null,
    standards: null,
    criteria: null,
    kpis: null,
    surveys: null,
    universities: null,
  });

  useEffect(() => {
    let alive = true;

    const load = async () => {
      const jobs = await Promise.allSettled([
        api.health(),
        qualityApi.frameworks.list(),
        qualityApi.standards.list(),
        qualityApi.criteria.list(),
        qualityApi.kpis.list(),
        surveyApi.list(),
        api.universities(),
      ]);

      if (!alive) return;

      const value = (index) =>
        jobs[index].status === "fulfilled" ? jobs[index].value : null;

      setData({
        loading: false,
        health: value(0),
        frameworks: value(1),
        standards: value(2),
        criteria: value(3),
        kpis: value(4),
        surveys: value(5),
        universities: value(6),
      });
    };

    load();

    return () => {
      alive = false;
    };
  }, []);

  const surveys = Array.isArray(data.surveys) ? data.surveys : [];

  const responses = surveys.reduce(
    (sum, item) => sum + (Number(item.response_count) || 0),
    0
  );

  const universityNames = Array.isArray(data.universities)
    ? data.universities.map((item) => item.name).filter(Boolean)
    : [];

  const shortcuts = [
    {
      show: can("framework.manage") || can("compliance.view"),
      to: "/quality",
      icon: "◈",
      title: "معايير الجودة",
      description: "الأطر والمعايير ومؤشرات الأداء",
    },
    {
      show: can("survey.generate") || can("survey.view_results"),
      to: "/surveys",
      icon: "▤",
      title: "الاستبيانات",
      description: "إدارة الاستبيانات ومتابعة الردود",
    },
    {
      show: can("data.import"),
      to: "/import",
      icon: "⇧",
      title: "استيراد البيانات",
      description: "رفع البيانات ومراجعة نتائج الاستيراد",
    },
    {
      show: true,
      to: "/structure",
      icon: "⌘",
      title: "الهيكل الأكاديمي",
      description: "الكليات والأقسام والبرامج",
    },
  ].filter((item) => item.show);

  return (
    <main className="main main--wide dashboard">
      <section className="dash-hero">
        <div className="dash-hero__content">
          <span className="dash-eyebrow">
            EDUQUALITY AI · SMART QUALITY WORKSPACE
          </span>

          <h1>مرحباً بعودتك، {user.first_name}</h1>

          <p>
            مساحة موحدة لمتابعة جودة التعليم وإدارة البيانات الأكاديمية.
          </p>

          <div className="dash-roles">
            {user.roles.map((role, index) => (
              <span className="chip" key={index}>
                {roleLabel(role)}
              </span>
            ))}

            {user.roles.some((role) => role.code === "super_admin") && (
              <span className="chip">
                وصول كامل
              </span>
            )}
          </div>
        </div>

        <div
          className="dash-hero__visual dash-hero__visual--image"
          aria-hidden="true"
        >
          <img src="/dashboard-hero.png" alt="" />
        </div>
      </section>

      <div className="dash-section-heading">
        <div>
          <span className="dash-eyebrow">OVERVIEW</span>
          <h2>نظرة عامة</h2>
        </div>
        <span className="dash-updated">
          {data.loading ? "جارٍ تحديث البيانات…" : "بيانات مباشرة من النظام"}
        </span>
      </div>

      <section className="dash-metrics" aria-label="ملخص بيانات المنصة">
        <Metric label="أطر الجودة" value={data.frameworks?.length} hint="إدارة الجودة" icon="◈" />
        <Metric label="معايير الجودة" value={data.standards?.length} hint="المعايير المسجلة" icon="◎" tone="metric-blue" />
        <Metric label="عناصر المعايير" value={data.criteria?.length} hint="متطلبات الجودة" icon="▦" tone="metric-teal" />
        <Metric label="مؤشرات الأداء" value={data.kpis?.length} hint="KPIs المسجلة" icon="⌁" tone="metric-violet" />
        <Metric label="الاستبيانات" value={data.surveys?.length} hint="إجمالي الاستبيانات" icon="▤" />
        <Metric label="الردود المستلمة" value={data.surveys ? responses : null} hint="من جميع الاستبيانات" icon="↗" tone="metric-blue" />
      </section>

      <div className="dash-columns">
        <section className="dash-panel">
          <div className="dash-panel__head">
            <div>
              <span className="dash-eyebrow">QUICK ACCESS</span>
              <h2>الوصول السريع</h2>
            </div>
          </div>

          <div className="dash-shortcuts">
            {shortcuts.map((item) => (
              <QuickLink key={item.to} {...item} />
            ))}
          </div>
        </section>

        <SystemStatus health={data.health} loading={data.loading} />
      </div>

      <div className="dash-columns dash-columns--bottom">
        <section className="dash-panel">
          <div className="dash-panel__head">
            <div>
              <span className="dash-eyebrow">RECENT ACTIVITY</span>
              <h2>الاستبيانات</h2>
            </div>

            {(can("survey.generate") || can("survey.view_results")) && (
              <Link className="dash-text-link" to="/surveys">
                عرض الكل ←
              </Link>
            )}
          </div>

          {data.surveys === null && !data.loading ? (
            <p className="dash-empty">
              بيانات الاستبيانات غير متاحة لهذه الصلاحية حالياً.
            </p>
          ) : surveys.length === 0 && !data.loading ? (
            <p className="dash-empty">
              لا توجد استبيانات مسجلة حتى الآن.
            </p>
          ) : (
            <div className="dash-survey-list">
              {(data.loading ? [] : surveys.slice(0, 4)).map((survey) => (
                <div className="dash-survey" key={survey.id}>
                  <span className="dash-survey__icon">▤</span>

                  <div className="dash-survey__main">
                    <strong>
                      {survey.course_name || survey.title || "استبيان بدون عنوان"}
                    </strong>
                    <small>
                      {Number(survey.response_count) || 0} رد
                    </small>
                  </div>

                  <span className={`dash-survey__status status--${survey.effective_status || "draft"}`}>
                    {STATUS[survey.effective_status] || "غير محدد"}
                  </span>
                </div>
              ))}

              {data.loading && (
                <p className="dash-empty">جارٍ تحميل الاستبيانات…</p>
              )}
            </div>
          )}
        </section>

        <section className="dash-panel dash-context-panel">
          <span className="dash-eyebrow">ACADEMIC CONTEXT</span>
          <h2>النطاق الأكاديمي</h2>
          <p>بيانات المؤسسة المرتبطة بحسابك.</p>

          <div className="dash-context-value">
            <span className="dash-context-icon">⌂</span>
            <div>
              <small>الجامعة</small>
              <strong>
                {universityNames.length
                  ? universityNames.join("، ")
                  : data.loading
                    ? "جارٍ التحميل…"
                    : "لا توجد بيانات متاحة"}
              </strong>
            </div>
          </div>

          <div className="dash-context-note">
            <span>✦</span> منصة داعمة لمتابعة الجودة والتحسين المستمر.
          </div>
        </section>
      </div>
    </main>
  );
}
