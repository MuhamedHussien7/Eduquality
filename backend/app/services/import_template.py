"""Builds the downloadable Excel template (with the real codes from the database)."""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AcademicYears, Departments, Faculties, Programs, Semesters

HEADER_FILL = PatternFill("solid", fgColor="1B6B57")
HEADER_FONT = Font(bold=True, color="FFFFFF")

INSTRUCTIONS = [
    "طريقة استخدام الملف",
    "",
    "1) الملف فيه 4 أوراق: المواد، الطلاب، الشعب، التسجيلات. استخدمي الأوراق التي تحتاجينها فقط، والباقي اتركيه أو احذفيه.",
    "2) الصفوف الموجودة في الأوراق هي أمثلة للتوضيح فقط. امسحيها واكتبي بياناتك مكانها (لا تغيّري صف العناوين).",
    "3) الأعمدة التي عليها علامة * مطلوبة.",
    "4) أكواد الكليات والأقسام والبرامج والأعوام والفصول يجب أن تطابق الموجود في النظام. راجعي ورقة (الأكواد).",
    "5) الاستيراد آمن: يتم فحص الملف أولًا وعرض النتيجة، ولا يتم حفظ شيء إلا بعد تأكيدك وبشرط ألا توجد أخطاء.",
    "6) رفع نفس الملف مرة ثانية لا يكرّر البيانات؛ يحدّث الموجود فقط.",
    "7) الطلاب بدون بريد إلكتروني يُنشأ لهم حساب غير مفعّل ببريد داخلي، ولا يحتاجون للدخول للموقع للرد على الاستبيانات المجهولة.",
    "8) في ورقة التسجيلات، إن لم تكتبي الشعبة تُعتبر الشعبة رقم 1 وتُنشأ تلقائيًا إن لم تكن موجودة.",
]

SAMPLES = {
    "المواد": (["كود المقرر *", "اسم المقرر *", "الساعات المعتمدة", "كود القسم", "كود الكلية"],
               [["IT351", "Computer Networks", 3, "IS", "FCI"], ["CS432", "Cloud Computing", 3, "CS", "FCI"]]),
    "الطلاب": (["كود الطالب *", "الاسم الكامل *", "البريد الإلكتروني", "كود البرنامج", "كود القسم", "المستوى", "الهاتف"],
               [["20210001", "أحمد محمد علي", "", "GEN", "IS", 4, ""], ["20210002", "سارة حسن إبراهيم", "", "GEN", "IS", 4, ""]]),
    "الشعب": (["كود المقرر *", "العام الدراسي *", "الفصل الدراسي *", "كود الشعبة", "السعة", "نمط الدراسة"],
              [["IT351", "2025/2026", "الفصل الثاني", "1", 100, "onsite"]]),
    "التسجيلات": (["كود الطالب *", "كود المقرر *", "العام الدراسي *", "الفصل الدراسي *", "كود الشعبة", "الحالة"],
                  [["20210001", "IT351", "2025/2026", "الفصل الثاني", "1", "enrolled"],
                   ["20210002", "IT351", "2025/2026", "الفصل الثاني", "1", "enrolled"]]),
}


def _sheet(wb, title, headers, rows, widths=None):
    ws = wb.create_sheet(title)
    ws.sheet_view.rightToLeft = True
    ws.append(headers)
    for r in rows:
        ws.append(r)
    for c in ws[1]:
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, h in enumerate(headers):
        ws.column_dimensions[chr(65 + i)].width = (widths[i] if widths else max(16, len(str(h)) + 4))
    ws.freeze_panes = "A2"
    return ws


def build_template(db: Session, university_id: int) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "تعليمات"
    ws.sheet_view.rightToLeft = True
    for line in INSTRUCTIONS:
        ws.append([line])
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 120
    for row in ws.iter_rows(min_row=2):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")

    for title, (headers, rows) in SAMPLES.items():
        _sheet(wb, title, headers, rows)

    ref = [["النوع", "الكود / الاسم", "الاسم", "يتبع"]]
    faculties = db.execute(select(Faculties.id, Faculties.code, Faculties.name)
                           .where(Faculties.university_id == university_id).order_by(Faculties.code)).all()
    fac_code = {i: c for i, c, _ in faculties}
    for _, c, n in faculties:
        ref.append(["كلية", c, n, ""])
    depts = db.execute(select(Departments.id, Departments.code, Departments.name, Departments.faculty_id)
                       .join(Faculties).where(Faculties.university_id == university_id)
                       .order_by(Departments.code)).all()
    dept_code = {i: c for i, c, _, _ in depts}
    for _, c, n, f in depts:
        ref.append(["قسم", c, n, fac_code.get(f, "")])
    for c, n, d in db.execute(select(Programs.code, Programs.name, Programs.department_id).join(Departments)
                              .join(Faculties).where(Faculties.university_id == university_id)
                              .order_by(Programs.code)):
        ref.append(["برنامج", c, n, dept_code.get(d, "")])
    for y, s in db.execute(select(AcademicYears.name, Semesters.name).join(Semesters)
                           .where(AcademicYears.university_id == university_id)
                           .order_by(AcademicYears.start_date, Semesters.start_date)):
        ref.append(["فصل دراسي", s, y, ""])
    ref_ws = _sheet(wb, "الأكواد", ref[0], ref[1:], widths=[16, 24, 40, 20])
    ref_ws.cell(row=len(ref) + 2, column=1, value="في عمودي العام والفصل استخدمي: (العام = عمود الاسم) و(الفصل = عمود الكود/الاسم).")

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
