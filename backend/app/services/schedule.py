"""Reads a schedule workbook, matches each row to a course, and stores the result."""
import datetime as dt
import difflib
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (AcademicYears, Courses, CourseSections, Departments, Faculties, Programs, ScheduleEntries, ScheduleUploads, Semesters)
from app.services.importer import FileError, cell_text, norm

MAX_ROWS = 5000
FUZZY_MATCH, FUZZY_AMBIGUOUS = 0.9, 0.6

COLUMNS = {
    "course_code": ["كود المقرر", "كود المادة", "الكود", "course code", "course_code", "code"],
    "course_name": ["اسم المقرر", "اسم المادة", "المقرر", "المادة", "course name", "course", "subject"],
    "instructor": ["المحاضر", "الدكتور", "عضو هيئة التدريس", "المدرس", "instructor", "lecturer", "doctor"],
    "section_code": ["الشعبة", "كود الشعبة", "section"],
    "day": ["اليوم", "day"],
    "start_time": ["من", "البداية", "وقت البداية", "start", "start time", "from"],
    "end_time": ["إلى", "الى", "النهاية", "وقت النهاية", "end", "end time", "to"],
    "room": ["القاعة", "المكان", "room", "hall", "location"],
}
DAYS = {"الاثنين": 0, "الثلاثاء": 1, "الاربعاء": 2, "الخميس": 3, "الجمعه": 4, "السبت": 5, "الاحد": 6,
        "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}


class ScheduleError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _time(v):
    if isinstance(v, dt.datetime):
        return v.time()
    if isinstance(v, dt.time):
        return v
    text = cell_text(v)
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p"):
        try:
            return dt.datetime.strptime(text.upper(), fmt).time()
        except ValueError:
            continue
    return None


def parse_schedule_file(data: bytes) -> list[dict]:
    try:
        wb = load_workbook(BytesIO(data), data_only=True)
    except Exception:
        raise FileError("invalid_file")
    alias = {norm(a): canon for canon, names in COLUMNS.items() for a in names + [canon]}
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        head = next((i for i, r in enumerate(rows) if any(c is not None and str(c).strip() for c in r)), None)
        if head is None:
            continue
        cols = {}
        for j, h in enumerate(rows[head]):
            if h is not None and norm(h) in alias:
                cols.setdefault(alias[norm(h)], j)
        if "course_code" not in cols and "course_name" not in cols:
            continue
        out = []
        for r in rows[head + 1:]:
            vals = {c: (r[j] if j < len(r) else None) for c, j in cols.items()}
            code, name = cell_text(vals.get("course_code")), cell_text(vals.get("course_name"))
            if not code and not name:
                continue
            out.append({
                "code": code, "name": name,
                "instructor": cell_text(vals.get("instructor")) or None,
                "section": cell_text(vals.get("section_code")) or None,
                "day": DAYS.get(norm(cell_text(vals.get("day")))) if "day" in cols else None,
                "start": _time(vals.get("start_time")), "end": _time(vals.get("end_time")),
                "room": cell_text(vals.get("room")) or None,
            })
            if len(out) > MAX_ROWS:
                raise ScheduleError("too_many_rows")
        return out
    raise ScheduleError("no_course_column")


class CourseIndex:
    def __init__(self, db: Session, university_id: int, department_id: int | None = None):
        stmt = select(Courses).where(
            Courses.university_id == university_id, Courses.is_active.is_(True)
        )
        if department_id is not None:
            stmt = stmt.where(Courses.department_id == department_id)
        self.courses = db.scalars(stmt).all()
        self.by_code = {norm(c.course_code): c for c in self.courses}
        self.by_name = {}
        for c in self.courses:
            self.by_name.setdefault(norm(c.name), []).append(c)

    def match(self, code: str, name: str):
        """-> (course | None, status, confidence)"""
        if code and norm(code) in self.by_code:
            return self.by_code[norm(code)], "matched", 1.0
        if name:
            n = norm(name)
            exact = self.by_name.get(n, [])
            if len(exact) == 1:
                return exact[0], "matched", 0.95
            best, best_ratio = None, 0.0
            for c in self.courses:
                ratio = difflib.SequenceMatcher(None, n, norm(c.name)).ratio()
                if ratio > best_ratio:
                    best, best_ratio = c, ratio
            if best_ratio >= FUZZY_MATCH:
                return best, "matched", round(best_ratio, 5)
            if best_ratio >= FUZZY_AMBIGUOUS:
                return best, "ambiguous", round(best_ratio, 5)
        return None, "unmatched", 0.0


def resolve_section(db: Session, course: Courses, semester_id: int, section_code: str | None):
    """The offering of `course` in the semester. Creates it when the schedule proves it is offered.
    Returns None only when the course has several sections and the schedule does not say which."""
    secs = db.scalars(select(CourseSections).where(
        CourseSections.course_id == course.id, CourseSections.semester_id == semester_id)).all()
    if section_code:
        for s in secs:
            if norm(s.section_code) == norm(section_code):
                return s
        code = section_code.strip()
    elif len(secs) == 1:
        return secs[0]
    elif len(secs) > 1:
        return None
    else:
        code = "1"
    sec = CourseSections(course_id=course.id, semester_id=semester_id, section_code=code)
    db.add(sec)
    db.flush()
    return sec


def create_schedule(db: Session, university_id: int, user_id: int, data: bytes, filename: str, *,
                    semester_id: int, program_id: int | None, department_id: int | None, level: int | None) -> int:
    ok = db.scalars(select(Semesters.id).join(AcademicYears).where(
        Semesters.id == semester_id, AcademicYears.university_id == university_id)).first()
    if ok is None:
        raise ScheduleError("invalid_semester")
    if department_id is not None:
        department = db.get(Departments, department_id)
        faculty = db.get(Faculties, department.faculty_id) if department else None
        if department is None or faculty is None:
            raise ScheduleError("invalid_department")
        if faculty.university_id != university_id:
            raise ScheduleError("invalid_department")

    if program_id is not None:
        program = db.get(Programs, program_id)
        department = db.get(Departments, program.department_id) if program else None
        faculty = db.get(Faculties, department.faculty_id) if department else None
        if program is None or department is None or faculty is None:
            raise ScheduleError("invalid_program")
        if faculty.university_id != university_id:
            raise ScheduleError("invalid_program")
        if department_id is not None and department_id != program.department_id:
            raise ScheduleError("academic_scope_mismatch")
        department_id = program.department_id

    rows = parse_schedule_file(data)
    if not rows:
        raise ScheduleError("empty_schedule")

    upload = ScheduleUploads(university_id=university_id, semester_id=semester_id, program_id=program_id,
                             department_id=department_id, level=level, file_url=f"inline:{filename}"[:500],
                             parse_status="parsed", uploaded_by=user_id, parsed_at=dt.datetime.now(dt.timezone.utc))
    db.add(upload)
    db.flush()
    index = CourseIndex(db, university_id, department_id)
    for r in rows:
        course, status, conf = index.match(r["code"], r["name"])
        section = resolve_section(db, course, semester_id, r["section"]) if course else None
        if course and section is None:
            status = "ambiguous"
        db.add(ScheduleEntries(
            schedule_upload_id=upload.id, course_section_id=section.id if section else None,
            raw_course_code=r["code"] or None, raw_course_name=r["name"] or None, raw_instructor=r["instructor"],
            day_of_week=r["day"], start_time=r["start"], end_time=r["end"], room=r["room"],
            match_status=status, match_confidence=conf))
    db.commit()
    return upload.id


def schedule_view(db: Session, upload_id: int, university_id: int) -> dict | None:
    up = db.get(ScheduleUploads, upload_id)
    if up is None or up.university_id != university_id:
        return None
    rows = db.execute(
        select(ScheduleEntries, CourseSections, Courses)
        .outerjoin(CourseSections, CourseSections.id == ScheduleEntries.course_section_id)
        .outerjoin(Courses, Courses.id == CourseSections.course_id)
        .where(ScheduleEntries.schedule_upload_id == upload_id).order_by(ScheduleEntries.id)).all()
    entries = [{
        "id": e.id, "raw_code": e.raw_course_code, "raw_name": e.raw_course_name,
        "raw_instructor": e.raw_instructor, "day_of_week": e.day_of_week, "room": e.room,
        "status": e.match_status, "confidence": float(e.match_confidence or 0),
        "course": {"id": c.id, "code": c.course_code, "name": c.name} if c else None,
        "section_code": s.section_code if s else None,
    } for e, s, c in rows]
    counts = {k: sum(1 for e in entries if e["status"] in group) for k, group in
              {"matched": ("matched", "manual"), "ambiguous": ("ambiguous",), "unmatched": ("unmatched",)}.items()}
    return {"id": up.id, "semester_id": up.semester_id, "program_id": up.program_id, "level": up.level,
            "filename": up.file_url.removeprefix("inline:"), "counts": counts, "total": len(entries), "entries": entries}


def fix_entry(db: Session, university_id: int, entry_id: int, course_id: int, section_code: str | None):
    entry = db.get(ScheduleEntries, entry_id)
    up = db.get(ScheduleUploads, entry.schedule_upload_id) if entry else None
    course = db.get(Courses, course_id)
    if entry is None or up is None or up.university_id != university_id:
        raise ScheduleError("not_found")
    if course is None or course.university_id != university_id:
        raise ScheduleError("invalid_course")
    if up.department_id is not None and course.department_id != up.department_id:
        raise ScheduleError("invalid_course")
    if up.program_id is not None:
        program = db.get(Programs, up.program_id)
        if program is None or course.department_id != program.department_id:
            raise ScheduleError("invalid_course")
    section = resolve_section(db, course, up.semester_id, section_code)
    if section is None:
        raise ScheduleError("section_required")
    entry.course_section_id, entry.match_status, entry.match_confidence = section.id, "manual", 1
    db.commit()
