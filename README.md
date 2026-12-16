# EduQuality AI

منصة إدارة جودة التعليم: فحص الاستيفاء (Gap Check)، توليد الاستبيانات من الجدول الدراسي وتحليلها، شات بوت على مستندات الجودة، والتنبؤ بالطلاب المتعثرين.

**Stack:** FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16 · React (Vite)

## التشغيل بـ Docker (الأسهل)

```bash
cp .env.example .env        # غيّري SECRET_KEY
docker compose up --build
```

| الخدمة | العنوان |
|---|---|
| الواجهة | http://localhost:5173 |
| الـ API | http://localhost:8000 |
| توثيق الـ API (Swagger) | http://localhost:8000/docs |

عند التشغيل، الـ API ينفّذ `alembic upgrade head` أوتوماتيك: ينشئ الـ 72 جدول، والأدوار والصلاحيات، وتمبلت استبانة المقرر.
لو الصفحة الرئيسية أظهرت "كل المكونات تعمل" يبقى كل حاجة متوصلة.

## التشغيل بدون Docker

```bash
# 1) PostgreSQL: أنشئي قاعدة eduquality ومستخدم eduquality (كلمة السر في .env)
# 2) Backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export POSTGRES_HOST=localhost                          # Windows: set POSTGRES_HOST=localhost
alembic upgrade head
uvicorn app.main:app --reload

# 3) Frontend (نافذة تانية)
cd frontend
npm install
npm run dev
```

## إنشاء أول مدير للنظام (مرة واحدة)

```bash
docker compose exec api python -m app.scripts.create_admin --email you@example.com --password "ChooseAStrongOne1"
```

بعدها سجّلي الدخول من http://localhost:5173 بنفس الإيميل وكلمة المرور.
كلمة المرور 8 حروف على الأقل (والحد الأقصى 72 بايت).

## الاختبارات

```bash
cd backend && pytest
```

## هيكل المشروع

```
backend/
  alembic/versions/      migrations (0001 الجداول، 0002 الأدوار، 0003 تمبلت الاستبانة)
  alembic/sql/           ملفات SQL اللي بتنفذها الـ migrations
  app/core/              الإعدادات والاتصال بالداتا بيز
  app/models/generated.py  موديلات ORM متولدة من الداتا بيز (لا تعدّليها يدوي)
  app/api/               المسارات (health + v1/...)
  scripts/generate_models.sh
  tests/
frontend/src/            React (RTL، عربي)
```

## قواعد شغل مهمة

**تعديل الداتا بيز** يتم دايمًا بـ migration، مش بتعديل الجداول يدوي:

```bash
cd backend
alembic revision -m "add something"     # اكتبي التعديل في الملف الجديد
alembic upgrade head
sh scripts/generate_models.sh           # يحدّث الموديلات من الداتا بيز
alembic check                           # لازم يقول: No new upgrade operations detected
```

الفهارس اللي فيها دوال (`lower(email)` وغيرها) الموديلات مش بتمثلها، لذلك Alembic بيتجاهلها بالاسم (راجعي `EXPRESSION_INDEXES` في `alembic/env.py`). لو أضفتي فهرس بدالة جديد، ضيفي اسمه هناك.

## خطة المراحل

- [x] المرحلة 1: هيكل المشروع والاتصال بالداتا بيز
- [ ] المرحلة 2: تسجيل الدخول والصلاحيات وإدارة الهيكل الأكاديمي
  - [x] 2أ: تسجيل الدخول (JWT) والصلاحيات وإنشاء المستخدمين
  - [x] 2ب: شاشات الكليات والأقسام والبرامج والأعوام والفصول الدراسية
  - [ ] 2ج: استيراد الطلاب والمواد من Excel
- [ ] المرحلة 3: توليد الاستبيانات من الجدول الدراسي
- [ ] المرحلة 4: تحليل الاستبيانات والتقارير
- [ ] المرحلة 5: فحص الاستيفاء (Gap Check)
- [ ] المرحلة 6: محلل المستندات والشات بوت
- [ ] المرحلة 7: التنبؤ وخطط التحسين
