import { useEffect, useState } from "react";
import { api } from "./api.js";

const EXPECTED_TABLES = 72;

function useCheck(fn) {
  const [state, setState] = useState({ status: "loading", data: null, error: null });
  useEffect(() => {
    let alive = true;
    fn()
      .then((data) => alive && setState({ status: "ok", data, error: null }))
      .catch((error) => alive && setState({ status: "fail", data: null, error: error.message }));
    return () => {
      alive = false;
    };
  }, []);
  return state;
}

function Row({ label, detail, status }) {
  const text = { loading: "جاري الفحص", ok: "يعمل", fail: "لا يعمل" }[status];
  return (
    <li className={`row row--${status}`}>
      <span className="dot" aria-hidden="true" />
      <div className="row__main">
        <strong>{label}</strong>
        <span className="row__detail">{detail}</span>
      </div>
      <span className="row__state">{text}</span>
    </li>
  );
}

export default function App() {
  const health = useCheck(api.health);
  const unis = useCheck(api.universities);

  const apiUp = health.status === "ok";
  const tablesOk = apiUp && health.data.tables === EXPECTED_TABLES;
  const allOk = apiUp && tablesOk && unis.status === "ok";

  return (
    <div className="page">
      <header className="top">
        <span className="brand">EduQuality AI</span>
        <span className="brand-sub">منصة إدارة جودة التعليم</span>
      </header>

      <main className="main">
        <h1>حالة النظام</h1>
        <p className="lead">
          {allOk
            ? "كل المكونات تعمل. المشروع جاهز لبدء بناء الشاشات."
            : "بنفحص اتصال الواجهة بالخادم وقاعدة البيانات."}
        </p>

        <ul className="checks">
          <Row
            label="الخادم (API)"
            detail={apiUp ? "FastAPI يستجيب على /api/health" : health.error ?? "—"}
            status={health.status}
          />
          <Row
            label="قاعدة البيانات"
            detail={apiUp ? `PostgreSQL متصلة، ${health.data.tables} جدول` : "—"}
            status={health.status === "ok" ? (health.data.database === "up" ? "ok" : "fail") : health.status}
          />
          <Row
            label="هيكل الجداول"
            detail={
              apiUp
                ? tablesOk
                  ? `الجداول الـ ${EXPECTED_TABLES} موجودة`
                  : `المتوقع ${EXPECTED_TABLES} جدول والموجود ${health.data.tables}`
                : "—"
            }
            status={health.status === "ok" ? (tablesOk ? "ok" : "fail") : health.status}
          />
          <Row
            label="قراءة البيانات"
            detail={
              unis.status === "ok"
                ? `الجامعات المسجلة: ${unis.data.map((u) => u.name).join("، ") || "لا يوجد"}`
                : unis.error ?? "—"
            }
            status={unis.status}
          />
        </ul>
      </main>
    </div>
  );
}
