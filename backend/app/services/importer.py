"""Excel import for courses, students, course sections and enrollments.

One workbook, up to four sheets (Arabic or English sheet / column names are accepted).
Everything runs inside one database transaction:
  preview -> process all rows, then ROLL BACK (nothing is saved, the report is exact)
  commit  -> process all rows, COMMIT only when there is not a single error
"""
import datetime as dt
import re
from collections import defaultdict
from dataclasses import dataclass, field
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (AcademicYears, AuditLogs, Courses, CourseSections, Departments, Enrollments,
                        Faculties, Programs, Semesters, Students, UserRoles, Users)
from app.services.users import get_system_role

MAX_ERRORS_PER_SHEET = 100
UNUSABLE_PASSWORD = "!unusable"   # never matches a real bcrypt hash -> the account cannot log in
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ENROLLMENT_STATUSES = {"enrolled", "dropped", "withdrawn", "completed"}
DELIVERY_MODES = {"onsite", "online", "hybrid"}


def norm(value) -> str:
    """Normalises headers / codes so 'Course Code', 'course_code' and 'كود المقرر ' all compare equal."""
    s = str(value).strip().lower().replace("_", " ").replace("ـ", "")
    for a in "أإآ":
        s = s.replace(a, "ا")
    s = s.replace("ة", "ه").replace("ى", "ي")
    return re.sub(r"\s+", " ", s)


# canonical column -> (aliases, required)
SHEETS = {
    "courses": {
        "label": "المواد",
        "names": ["المواد", "المقررات", "courses", "course"],
        "columns": {
            "course_code": (["كود المقرر", "كود المادة", "course code", "course_code", "code"], True),
            "name": (["اسم المقرر", "اسم المادة", "course name", "name"], True),
            "credit_hours": (["الساعات المعتمدة", "عدد الساعات", "credit hours", "credits"], False),
            "department_code": (["كود القسم", "department code", "department"], False),
            "faculty_code": (["كود الكلية", "faculty code", "faculty"], False),
            "description": (["وصف", "description"], False),
        },
    },
    "students": {
        "label": "الطلاب",
        "names": ["الطلاب", "students", "student"],
        "columns": {
            "student_code": (["كود الطالب", "رقم الجلوس", "الرقم الجامعي", "student code", "student id", "id"], True),
            "full_name": (["الاسم الكامل", "الاسم", "اسم الطالب", "full name", "name"], False),
            "first_name": (["الاسم الأول", "first name"], False),
            "last_name": (["اسم العائلة", "last name"], False),
            "email": (["البريد الإلكتروني", "الايميل", "email", "e-mail"], False),
            "program_code": (["كود البرنامج", "program code", "program"], False),
            "department_code": (["كود القسم", "department code", "department"], False),
            "level": (["المستوى", "الفرقة", "level"], False),
            "phone": (["الهاتف", "التليفون", "phone"], False),
        },
    },
    "sections": {
        "label": "الشعب",
        "names": ["الشعب", "sections", "section"],
        "columns": {
            "course_code": (["كود المقرر", "كود المادة", "course code", "course_code"], True),
            "academic_year": (["العام الدراسي", "العام", "academic year", "year"], True),
            "semester": (["الفصل الدراسي", "الفصل", "semester", "term"], True),
            "section_code": (["كود الشعبة", "الشعبة", "section code", "section"], False),
            "capacity": (["السعة", "capacity"], False),
            "delivery_mode": (["نمط الدراسة", "delivery mode", "mode"], False),
        },
    },
    "enrollments": {
        "label": "التسجيلات",
        "names": ["التسجيلات", "enrollments", "enrollment"],
        "columns": {
            "student_code": (["كود الطالب", "رقم الجلوس", "الرقم الجامعي", "student code", "student id"], True),
            "course_code": (["كود المقرر", "كود المادة", "course code", "course_code"], True),
            "academic_year": (["العام الدراسي", "العام", "academic year", "year"], True),
            "semester": (["الفصل الدراسي", "الفصل", "semester", "term"], True),
            "section_code": (["كود الشعبة", "الشعبة", "section code", "section"], False),
            "status": (["الحالة", "status"], False),
        },
    },
}
ORDER = ["courses", "students", "sections", "enrollments"]  # later sheets may refer to earlier ones


class RowError(Exception):
    pass


@dataclass
class SheetReport:
    key: str
    label: str
    found: bool = False
    rows: int = 0
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    notes: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    error_count: int = 0

    def error(self, row, message):
        self.error_count += 1
        if len(self.errors) < MAX_ERRORS_PER_SHEET:
            self.errors.append({"row": row, "message": message})

    def as_dict(self):
        return {"sheet": self.key, "label": self.label, "found": self.found, "rows": self.rows,
                "created": self.created, "updated": self.updated, "unchanged": self.unchanged,
                "notes": self.notes, "errors": self.errors, "error_count": self.error_count}


def cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (dt.datetime, dt.date)):
        return v.date().isoformat() if isinstance(v, dt.datetime) else v.isoformat()
    return str(v).strip()


def to_int(text: str, label: str):
    if text == "":
        return None
    try:
        f = float(text)
    except ValueError:
        raise RowError(f"'{label}' يجب أن يكون رقمًا صحيحًا (القيمة: {text})")
    if not f.is_integer() or f < 0:
        raise RowError(f"'{label}' يجب أن يكون رقمًا صحيحًا موجبًا (القيمة: {text})")
    return int(f)


class Context:
    def __init__(self, db: Session, university_id: int, scope: dict | None = None):
        self.db, self.uid = db, university_id
        self.scoped = scope is not None and not scope.get("all", False)
        self.department_ids = set(scope.get("department_ids", ())) if self.scoped else set()
        self.faculty_ids = set(scope.get("faculty_ids", ())) if self.scoped else set()
        if self.scoped and self.department_ids:
            self.faculty_ids.update(db.scalars(
                select(Departments.faculty_id).where(Departments.id.in_(self.department_ids))
            ).all())
        self.program_ids = set(db.scalars(
            select(Programs.id).where(Programs.department_id.in_(self.department_ids))
        ).all()) if self.scoped and self.department_ids else set()
        faculty_stmt = select(Faculties.id, Faculties.code).where(Faculties.university_id == university_id)
        if self.scoped:
            faculty_stmt = faculty_stmt.where(Faculties.id.in_(self.faculty_ids))
        self.faculty_by_code = {norm(c): i for i, c in db.execute(faculty_stmt)}
        self.depts = defaultdict(list)       # code -> [(id, faculty_id)]
        dept_stmt = select(Departments.id, Departments.code, Departments.faculty_id).join(Faculties).where(
            Faculties.university_id == university_id)
        if self.scoped:
            dept_stmt = dept_stmt.where(Departments.id.in_(self.department_ids))
        for i, c, f in db.execute(dept_stmt):
            self.depts[norm(c)].append((i, f))
        self.progs = defaultdict(list)       # code -> [(id, department_id)]
        program_stmt = select(Programs.id, Programs.code, Programs.department_id).join(
            Departments).join(Faculties).where(Faculties.university_id == university_id)
        if self.scoped:
            program_stmt = program_stmt.where(Departments.id.in_(self.department_ids))
        for i, c, d in db.execute(program_stmt):
            self.progs[norm(c)].append((i, d))
        self.semesters = {(norm(y), norm(s)): i for i, y, s in db.execute(
            select(Semesters.id, AcademicYears.name, Semesters.name).join(AcademicYears)
            .where(AcademicYears.university_id == university_id))}
        course_stmt = select(Courses).where(Courses.university_id == university_id)
        student_stmt = select(Students).where(Students.university_id == university_id)
        if self.scoped:
            course_stmt = course_stmt.where(Courses.department_id.in_(self.department_ids))
            student_stmt = student_stmt.where(Students.program_id.in_(self.program_ids))
        self.courses = {norm(c.course_code): c for c in db.scalars(course_stmt)}
        self.students = {norm(s.student_code): s for s in db.scalars(student_stmt)}
        self.sections = {}
        section_stmt = select(CourseSections).join(Courses).where(Courses.university_id == university_id)
        if self.scoped:
            section_stmt = section_stmt.where(Courses.department_id.in_(self.department_ids))
        for section in db.scalars(section_stmt):
            self.sections[(section.course_id, section.semester_id, norm(section.section_code))] = section
        enrollment_stmt = select(Enrollments).join(Students).join(CourseSections).join(
            Courses, Courses.id == CourseSections.course_id
        ).where(Students.university_id == university_id, Courses.university_id == university_id)
        if self.scoped:
            enrollment_stmt = enrollment_stmt.where(
                Students.program_id.in_(self.program_ids),
                Courses.department_id.in_(self.department_ids),
            )
        self.enrollments = {(e.student_id, e.course_section_id): e for e in db.scalars(enrollment_stmt)}
        self.student_role = get_system_role(db, "student")

    # ---- lookups ----
    def department(self, code, faculty_code=""):
        if not code:
            return None
        matches = self.depts.get(norm(code), [])
        if faculty_code:
            fid = self.faculty_by_code.get(norm(faculty_code))
            if fid is None:
                raise RowError(f"كود الكلية '{faculty_code}' غير موجود")
            matches = [m for m in matches if m[1] == fid]
        if not matches:
            raise RowError(f"كود القسم '{code}' غير موجود")
        if len(matches) > 1:
            raise RowError(f"كود القسم '{code}' موجود في أكثر من كلية، أضيفي كود الكلية")
        return matches[0][0]

    def program(self, code, department_code=""):
        if not code:
            return None
        matches = self.progs.get(norm(code), [])
        if department_code:
            dept_id = self.department(department_code)
            matches = [m for m in matches if m[1] == dept_id]
        if not matches:
            raise RowError(f"كود البرنامج '{code}' غير موجود")
        if len(matches) > 1:
            raise RowError(f"كود البرنامج '{code}' موجود في أكثر من قسم، أضيفي كود القسم")
        return matches[0][0]

    def semester(self, year, semester):
        sid = self.semesters.get((norm(year), norm(semester)))
        if sid is None:
            raise RowError(f"الفصل '{semester}' في العام '{year}' غير موجود في التقويم الدراسي")
        return sid

    def course(self, code):
        c = self.courses.get(norm(code))
        if c is None:
            raise RowError(f"المقرر '{code}' غير موجود (أضيفيه في ورقة المواد)")
        return c


# ---------------------------------------------------------------- sheet handlers
def handle_course(ctx: Context, r: dict, rep: SheetReport, seen: set):
    code, name = r["course_code"], r["name"]
    if norm(code) in seen:
        raise RowError(f"المقرر '{code}' مكرر في الملف")
    seen.add(norm(code))
    credit = to_int(r.get("credit_hours", ""), "الساعات المعتمدة")
    dept_id = ctx.department(r.get("department_code", ""), r.get("faculty_code", ""))
    c = ctx.courses.get(norm(code))
    if c is None:
        if ctx.scoped and dept_id is None:
            raise RowError("كود القسم مطلوب لإضافة مقرر داخل نطاق الكلية")
        c = Courses(university_id=ctx.uid, course_code=code, name=name, credit_hours=credit,
                    department_id=dept_id, description=r.get("description") or None)
        ctx.db.add(c)
        ctx.db.flush()
        ctx.courses[norm(code)] = c
        rep.created += 1
        return
    changes = {"name": name}
    if credit is not None:
        changes["credit_hours"] = credit
    if dept_id is not None:
        changes["department_id"] = dept_id
    if r.get("description"):
        changes["description"] = r["description"]
    apply_changes(c, changes, rep)


def apply_changes(obj, changes: dict, rep: SheetReport):
    dirty = {k: v for k, v in changes.items() if getattr(obj, k) != v}
    for k, v in dirty.items():
        setattr(obj, k, v)
    rep.updated += 1 if dirty else 0
    rep.unchanged += 0 if dirty else 1


def split_name(r: dict):
    if r.get("first_name"):
        return r["first_name"], r.get("last_name", "")
    parts = r.get("full_name", "").split(None, 1)
    if not parts:
        raise RowError("اسم الطالب مطلوب (الاسم الكامل أو الاسم الأول)")
    return parts[0], parts[1] if len(parts) > 1 else ""


def handle_student(ctx: Context, r: dict, rep: SheetReport, seen: set):
    code = r["student_code"]
    if norm(code) in seen:
        raise RowError(f"الطالب '{code}' مكرر في الملف")
    seen.add(norm(code))
    first, last = split_name(r)
    email = r.get("email", "")
    if email and not EMAIL_RE.match(email):
        raise RowError(f"البريد الإلكتروني غير صالح: {email}")
    program_id = ctx.program(r.get("program_code", ""), r.get("department_code", ""))
    level = to_int(r.get("level", ""), "المستوى")

    s = ctx.students.get(norm(code))
    if s is None:
        if ctx.scoped and program_id is None:
            raise RowError("كود البرنامج مطلوب لإضافة طالب داخل نطاق الكلية")
        email = (email or f"{code}@students.invalid").lower()
        if ctx.db.scalars(select(Users.id).where(Users.email.ilike(email)).limit(1)).first():
            raise RowError(f"البريد الإلكتروني مستخدم بالفعل: {email}")
        user = Users(email=email, password_hash=UNUSABLE_PASSWORD, first_name=first, last_name=last,
                     phone=r.get("phone") or None, is_active=False, is_verified=False)
        ctx.db.add(user)
        ctx.db.flush()
        ctx.db.add(UserRoles(user_id=user.id, role_id=ctx.student_role.id, university_id=ctx.uid))
        s = Students(user_id=user.id, university_id=ctx.uid, program_id=program_id, student_code=code,
                     current_level=level, academic_status="active")
        ctx.db.add(s)
        ctx.db.flush()
        ctx.students[norm(code)] = s
        rep.created += 1
        return

    user = ctx.db.get(Users, s.user_id)
    if email and email.lower() != user.email.lower():
        if ctx.db.scalars(select(Users.id).where(Users.email.ilike(email), Users.id != user.id).limit(1)).first():
            raise RowError(f"البريد الإلكتروني مستخدم بالفعل: {email}")
    changes_user = {"first_name": first, "last_name": last}
    if email:
        changes_user["email"] = email.lower()
    if r.get("phone"):
        changes_user["phone"] = r["phone"]
    changes_student = {}
    if program_id is not None:
        changes_student["program_id"] = program_id
    if level is not None:
        changes_student["current_level"] = level
    dirty_u = {k: v for k, v in changes_user.items() if getattr(user, k) != v}
    dirty_s = {k: v for k, v in changes_student.items() if getattr(s, k) != v}
    for k, v in dirty_u.items():
        setattr(user, k, v)
    for k, v in dirty_s.items():
        setattr(s, k, v)
    rep.updated += 1 if (dirty_u or dirty_s) else 0
    rep.unchanged += 0 if (dirty_u or dirty_s) else 1


def get_or_create_section(ctx: Context, course, sem_id, section_code, rep=None, **extra):
    key = (course.id, sem_id, norm(section_code))
    sec = ctx.sections.get(key)
    if sec is None:
        sec = CourseSections(course_id=course.id, semester_id=sem_id, section_code=section_code, **extra)
        ctx.db.add(sec)
        ctx.db.flush()
        ctx.sections[key] = sec
        return sec, True
    return sec, False


def handle_section(ctx: Context, r: dict, rep: SheetReport, seen: set):
    course = ctx.course(r["course_code"])
    sem_id = ctx.semester(r["academic_year"], r["semester"])
    code = r.get("section_code") or "1"
    key = (norm(course.course_code), sem_id, norm(code))
    if key in seen:
        raise RowError("الشعبة مكررة في الملف")
    seen.add(key)
    capacity = to_int(r.get("capacity", ""), "السعة")
    mode = (r.get("delivery_mode") or "").strip().lower() or None
    if mode and mode not in DELIVERY_MODES:
        allowed = ", ".join(sorted(DELIVERY_MODES))
        raise RowError(f"نمط الدراسة '{mode}' غير صالح (المسموح: {allowed})")
    sec, created = get_or_create_section(ctx, course, sem_id, code, capacity=capacity, delivery_mode=mode)
    if created:
        rep.created += 1
    else:
        changes = {}
        if capacity is not None:
            changes["capacity"] = capacity
        if mode:
            changes["delivery_mode"] = mode
        apply_changes(sec, changes, rep)


def handle_enrollment(ctx: Context, r: dict, rep: SheetReport, seen: set):
    student = ctx.students.get(norm(r["student_code"]))
    if student is None:
        raise RowError(f"الطالب '{r['student_code']}' غير موجود (أضيفيه في ورقة الطلاب)")
    course = ctx.course(r["course_code"])
    sem_id = ctx.semester(r["academic_year"], r["semester"])
    status = (r.get("status") or "enrolled").lower()
    if status not in ENROLLMENT_STATUSES:
        raise RowError(f"الحالة '{status}' غير صالحة (المسموح: {', '.join(sorted(ENROLLMENT_STATUSES))})")
    code = r.get("section_code") or "1"
    dup_key = (student.id, course.id, sem_id, norm(code))
    if dup_key in seen:
        raise RowError("التسجيل مكرر في الملف")
    seen.add(dup_key)
    sec, auto = get_or_create_section(ctx, course, sem_id, code)
    if auto:
        rep.notes.append(f"تم إنشاء شعبة '{code}' للمقرر {course.course_code} تلقائيًا")
    key = (student.id, sec.id)
    e = ctx.enrollments.get(key)
    if e is None:
        e = Enrollments(student_id=student.id, course_section_id=sec.id, enrollment_status=status,
                        enrollment_date=dt.date.today())
        ctx.db.add(e)
        ctx.db.flush()
        ctx.enrollments[key] = e
        rep.created += 1
    else:
        apply_changes(e, {"enrollment_status": status}, rep)


HANDLERS = {"courses": handle_course, "students": handle_student,
            "sections": handle_section, "enrollments": handle_enrollment}


# ---------------------------------------------------------------- parsing + driver
class FileError(Exception):
    pass


def read_sheet(ws, spec, rep: SheetReport):
    """Returns [(excel_row_number, {canonical: text})] or None when the header is unusable."""
    rows = list(ws.iter_rows(values_only=True))
    header_idx = next((i for i, row in enumerate(rows) if any(c is not None and str(c).strip() for c in row)), None)
    if header_idx is None:
        rep.found = True
        return []
    alias_map = {}
    for canon, (aliases, _) in spec["columns"].items():
        for a in aliases + [canon]:
            alias_map[norm(a)] = canon
    col_index = {}
    for j, h in enumerate(rows[header_idx]):
        if h is not None and norm(h) in alias_map:
            col_index.setdefault(alias_map[norm(h)], j)
    missing = [spec["columns"][c][0][0] for c, (_, req) in spec["columns"].items() if req and c not in col_index]
    # students need a name from either full_name or first_name
    if spec is SHEETS["students"] and "full_name" not in col_index and "first_name" not in col_index:
        missing.append("الاسم الكامل")
    if missing:
        rep.error(header_idx + 1, "الأعمدة المطلوبة غير موجودة: " + "، ".join(missing))
        return None
    out = []
    for i in range(header_idx + 1, len(rows)):
        values = {c: cell_text(rows[i][j]) if j < len(rows[i]) else "" for c, j in col_index.items()}
        if any(values.values()):
            out.append((i + 1, values))
    return out


def run_import(db: Session, university_id: int, data: bytes, *, commit: bool, user_id: int | None = None, scope: dict | None = None) -> dict:
    try:
        wb = load_workbook(BytesIO(data), data_only=True)
    except Exception:
        raise FileError("invalid_file")

    ctx = Context(db, university_id, scope)
    by_name = {}
    for ws in wb.worksheets:
        by_name[norm(ws.title)] = ws

    reports = []
    for key in ORDER:
        spec = SHEETS[key]
        rep = SheetReport(key=key, label=spec["label"])
        reports.append(rep)
        ws = next((by_name[norm(n)] for n in spec["names"] if norm(n) in by_name), None)
        if ws is None:
            continue
        rep.found = True
        rows = read_sheet(ws, spec, rep)
        if rows is None:
            continue
        rep.rows = len(rows)
        seen = set()
        for row_no, values in rows:
            missing = [spec["columns"][c][0][0] for c, (_, req) in spec["columns"].items() if req and not values.get(c)]
            if missing:
                rep.error(row_no, "حقول مطلوبة فارغة: " + "، ".join(missing))
                continue
            try:
                with db.begin_nested():
                    HANDLERS[key](ctx, values, rep, seen)
            except RowError as e:
                rep.error(row_no, str(e))
            except Exception:  # unexpected database problem for this row
                rep.error(row_no, "تعذر حفظ هذا الصف (بيانات غير متوقعة)")
        rep.notes = sorted(set(rep.notes))[:20]

    total_errors = sum(r.error_count for r in reports)
    found_any = any(r.found for r in reports)
    committed = False
    if commit and found_any and total_errors == 0:
        db.add(AuditLogs(user_id=user_id, action="import.commit", entity_type="import", university_id=university_id,
                         details=", ".join(f"{r.key}: +{r.created} ~{r.updated}" for r in reports if r.found)))
        db.commit()
        committed = True
    else:
        db.rollback()
    return {"ok": found_any and total_errors == 0, "committed": committed,
            "found_any": found_any, "sheets": [r.as_dict() for r in reports]}
