"""Builds the 'تحليل استبانة مقرر دراسي' Word report in the faculty's format (RTL, Arabic)."""
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Emu, Inches, Pt, RGBColor, Twips

FONT = "Arial"
BLUE = RGBColor(0x00, 0x70, 0xC0)
LOGO = Path(__file__).resolve().parent.parent / "assets" / "qa_logo.jpg"
TOTAL_W = 9360  # 6.5in of usable width (Letter, 1in side margins)

HEADER_AR = ["جامعـــة بنى ســـويف", "كليــــة الحاسبات و الذكاء الاصطناعى", "وحدة ضمان الجودة (لجنة الاستبيانات)"]
HEADER_EN = ["Beni-Suef University", "Faculty of Computers & Artificial Intelligence", "Quality Assurance Unit"]
SECTION_FILL = "FFFF00"


# ------------------------------------------------------------------ low-level helpers
def _el(tag, **attrs):
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn(k.replace("_", ":", 1)), str(v))
    return e


def style_run(run, size=11, bold=False, color=None, italic=False, underline=False):
    run.font.name, run.font.size, run.font.bold = FONT, Pt(size), bold
    run.font.italic, run.font.underline = italic, underline
    if color is not None:
        run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    fonts = rPr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = _el("w:rFonts")
        rPr.insert(0, fonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(a), FONT)
    rPr.append(_el("w:rtl"))
    rPr.append(_el("w:szCs", w_val=int(size * 2)))
    if bold:
        rPr.append(_el("w:bCs"))


def rtl(par, align=None, before=0, after=0, keep_next=False):
    """Right-to-left paragraph. align: None (start = right) | 'center' | 'left'"""
    pPr = par._p.get_or_add_pPr()
    pPr.insert(0, _el("w:bidi"))
    if align == "center":
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align == "left":                       # in a bidi paragraph 'right' means the left edge
        par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    par.paragraph_format.space_before, par.paragraph_format.space_after = Pt(before), Pt(after)
    par.paragraph_format.keep_with_next = keep_next
    return par


def text(par, value, **kw):
    style_run(par.add_run(value), **kw)
    return par


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(_el("w:shd", w_val="clear", w_color="auto", w_fill=fill))


def borders(table, size=4, color="000000", none=False):
    tblPr = table._tbl.tblPr
    b = _el("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b.append(_el(f"w:{edge}", w_val="nil" if none else "single", w_sz=0 if none else size,
                     w_space=0, w_color=color))
    tblPr.append(b)


def make_table(doc, rows, widths, *, bordered=True):
    t = doc.add_table(rows=rows, cols=len(widths))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    tblPr = t._tbl.tblPr
    tblPr.append(_el("w:bidiVisual"))
    tblPr.append(_el("w:tblLayout", w_type="fixed"))
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = _el("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(sum(widths)))
    tblW.set(qn("w:type"), "dxa")
    borders(t, none=not bordered)
    grid = t._tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths):
        gc.set(qn("w:w"), str(w))
    for row in t.rows:
        for cell, w in zip(row.cells, widths):
            cell.width = Twips(w)
    return t


def fmt(v):
    return f"{v:g}" if isinstance(v, float) else v


def set_cell(cell, value, size=10, bold=False, align="center", color=None, fill=None, italic=False, keep_next=False):
    cell.text = ""
    par = rtl(cell.paragraphs[0], align=align, keep_next=keep_next)
    text(par, "" if value is None else str(fmt(value)), size=size, bold=bold, color=color, italic=italic)
    cell.vertical_alignment = 1  # center
    if fill:
        shade(cell, fill)
    return cell


def no_split(row):
    row._tr.get_or_add_trPr().append(_el("w:cantSplit"))


def repeat_header(row):
    row._tr.get_or_add_trPr().append(_el("w:tblHeader"))


def field(par, instr, size=9):
    for kind, extra in (("begin", None), (None, instr), ("end", None)):
        run = par.add_run()
        style_run(run, size=size)
        if kind:
            run._r.append(_el("w:fldChar", w_fldCharType=kind))
        else:
            it = _el("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = f" {instr} "
            run._r.append(it)


# ------------------------------------------------------------------ builder
def build_report(r: dict) -> bytes:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Twips(12240), Twips(15840)
    sec.left_margin = sec.right_margin = Inches(1)
    sec.top_margin, sec.bottom_margin = Inches(0.6), Inches(0.7)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = FONT, Pt(11)

    # ---- header: Arabic | logo | English
    h = make_table(doc, 1, [3700, 1960, 3700], bordered=False)
    ar, mid, en = h.rows[0].cells
    ar.text = en.text = ""
    for i, line in enumerate(HEADER_AR):
        par = rtl(ar.paragraphs[0] if i == 0 else ar.add_paragraph(), align="center")
        text(par, line, size=12, bold=True)
    for i, line in enumerate(HEADER_EN):
        par = en.paragraphs[0] if i == 0 else en.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        style_run(par.add_run(line), size=10, bold=True)
        par._p.get_or_add_pPr().append(_el("w:bidi", w_val=0))
    mid.text = ""
    mp = rtl(mid.paragraphs[0], align="center")
    if LOGO.exists():
        mp.add_run().add_picture(str(LOGO), width=Inches(1.1))
    for c in (ar, mid, en):
        c.vertical_alignment = 1

    # ---- title
    rtl(doc.add_paragraph(), before=4)
    text(rtl(doc.add_paragraph(), align="center", after=2), "تحليل استبانة مقرر دراسي", size=26, bold=True, color=BLUE)
    text(rtl(doc.add_paragraph(), align="center", after=8),
         f"(الفصل الدراسي {r['semester']} العام الأكاديمي {r['year']})", size=13, bold=True)

    # ---- info table
    text(rtl(doc.add_paragraph(), after=3, keep_next=True), "معلومات عن الاستبانة:", size=12, bold=True, color=BLUE, underline=True)
    rate = f"{r['responses']} ({r['response_rate']}%)" if r["response_rate"] is not None else str(r["responses"])
    code = f"{r['course_name']} ({r['course_code']})" if r["course_code"] else r["course_name"]
    w = [2900, 1900, 2100, 2460]
    t = make_table(doc, 7, w)
    rows = [
        ("اسم المقرر (كود):", code, None, None),
        ("القسم:", r["department"] or "—", "العام الجامعي:", r["year"]),
        ("البرنامج:", r["program"] or "عام", "الفصل الدراسي:", r["semester"]),
        ("الفرقة:", r["level"] or "—", None, None),
        ("عدد الطلاب:", r["enrolled"], "عدد الاستجابات (%):", rate),
        ("أسماء أعضاء التدريس في المقرر:", "، ".join(r["instructors"]) or "—", None, None),
        ("أسماء الهيئة المعاونة (إن وجد):", "—", None, None),
    ]
    for i, (l1, v1, l2, v2) in enumerate(rows):
        c = t.rows[i].cells
        set_cell(c[0], l1, bold=True, fill="F2F2F2")
        if l2 is None:
            merged = c[1].merge(c[3])
            set_cell(merged, v1, bold=True)
        else:
            set_cell(c[1], v1, bold=True)
            set_cell(c[2], l2, bold=True, fill="F2F2F2")
            set_cell(c[3], v2, bold=True)

    # ---- part 1
    text(rtl(doc.add_paragraph(), before=10, after=3, keep_next=True), "الجزء الأول (أسئلة محددة الإجابات)", size=12, bold=True, color=BLUE, underline=True)
    first = next((x for s in r["sections"] for x in s["questions"]), None)
    labels = [o["text"] for o in first["options"]] if first else ["أوافق بشدة", "أوافق", "صحيح إلى حد ما", "لا أوافق", "لا أوافق بشدة"]
    widths = [520, 3700] + [800] * len(labels) + [1140]
    widths[1] = TOTAL_W - sum(widths) + widths[1]
    n_rows = 2 + sum(1 + len(s["questions"]) for s in r["sections"]) + 1
    t = make_table(doc, n_rows, widths)
    hdr1, hdr2 = t.rows[0].cells, t.rows[1].cells
    set_cell(hdr1[0].merge(hdr2[0]), "م", bold=True, fill="D9E2F3")
    set_cell(hdr1[1].merge(hdr2[1]), "السؤال", bold=True, fill="D9E2F3")
    set_cell(hdr1[2].merge(hdr1[1 + len(labels)]), "الاستجابة (%)", bold=True, fill="D9E2F3")
    set_cell(hdr1[-1].merge(hdr2[-1]), "متوسط نسبة الرضا", bold=True, size=9, fill="D9E2F3")
    for i, label in enumerate(labels):
        set_cell(hdr2[2 + i], label, bold=True, size=9, fill="D9E2F3")
    repeat_header(t.rows[0])
    repeat_header(t.rows[1])

    ri = 2
    for s in r["sections"]:
        cells = t.rows[ri].cells
        set_cell(cells[0].merge(cells[-1]), s["title"], bold=True, align="start", fill=SECTION_FILL, keep_next=True)
        no_split(t.rows[ri])
        ri += 1
        for x in s["questions"]:
            c = t.rows[ri].cells
            set_cell(c[0], f"{x['no']}.", size=10)
            set_cell(c[1], x["text"], size=10, align="start")
            for i, o in enumerate(x["options"]):
                set_cell(c[2 + i], o["pct"] if x["answered"] else "—", size=10)
            set_cell(c[-1], x["satisfaction"] if x["satisfaction"] is not None else "—", bold=True, color=BLUE)
            no_split(t.rows[ri])
            ri += 1
    c = t.rows[ri].cells
    set_cell(c[0].merge(c[1 + len(labels)]), "المتوسط العام لنسبة الرضا عن المقرر", bold=True, fill="F2F2F2")
    set_cell(c[-1], r["overall"] if r["overall"] is not None else "—", bold=True, color=BLUE, fill="F2F2F2")

    th = r["thresholds"]
    note = rtl(doc.add_paragraph(), before=4, after=8)
    text(note, f"* النسبة أقل من {th['low_below']}% تعبر عن عدم الرضا عن مستوى أداء الممارسة، النسبة من {th['low_below']}% "
               f"إلى {th['excellent_from']}% تعني راضي عن مستوى أداء الممارسة، النسبة من {th['excellent_from']}% إلى 100% "
               "تعني تحقق الممارسة متحققة بشكل منتظم وبجودة عالية.", size=9)
    if r["responses"] and r["response_rate"] is not None and r["response_rate"] < 30:
        text(rtl(doc.add_paragraph(), after=6), "ملاحظة: نسبة الاستجابة منخفضة، ويُفضّل تفسير النتائج بحذر.", size=9, italic=True)

    # ---- part 2
    text(rtl(doc.add_paragraph(), before=6, after=4, keep_next=True), "الجزء الثاني: أسئلة مفتوحة", size=12, bold=True, color=BLUE, underline=True)
    for q in r["open_questions"]:
        p = rtl(doc.add_paragraph(), before=6, after=2, keep_next=True)
        text(p, q["text"], size=11, bold=True)
        text(p, f"   {q['count']} استجابة", size=9, color=RGBColor(0x59, 0x59, 0x59))
        if q["themes"]:
            tp = rtl(doc.add_paragraph(), after=3, keep_next=True)
            text(tp, "أبرز المحاور (تحليل آلي): " + " • ".join(f"{t['label']} ({t['count']})" for t in q["themes"][:4]),
                 size=9, italic=True, color=RGBColor(0x59, 0x59, 0x59))
        for c in q["comments"]:
            bp = rtl(doc.add_paragraph(style="List Bullet"), after=1)
            text(bp, c["text"], size=10)
        if q["none_count"]:
            text(rtl(doc.add_paragraph(), after=2), f"إجابات «لا يوجد» أو «لا شيء»: {q['none_count']}", size=9, italic=True, color=RGBColor(0x59, 0x59, 0x59))
        if q["more"]:
            text(rtl(doc.add_paragraph(), after=2), f"و {q['more']} تعليق آخر غير معروض", size=9, italic=True)

    text(rtl(doc.add_paragraph(), align="center", before=12, after=10, keep_next=True), "-------- نهاية التحليل -----------", size=11, bold=True)
    sig = make_table(doc, 2, [4000, 1360, 4000], bordered=False)
    set_cell(sig.rows[0].cells[0], "مسؤول لجنة الاستبيانات", bold=True, size=11)
    set_cell(sig.rows[0].cells[2], "منسق لجنة الجودة بالكلية", bold=True, size=11)
    for c in sig.rows[1].cells:
        set_cell(c, "", size=11)
    sig.rows[1]._tr.get_or_add_trPr().append(_el("w:trHeight", w_val=800, w_hRule="atLeast"))
    no_split(sig.rows[0])
    no_split(sig.rows[1])
    sig.rows[0].cells[0].paragraphs[0].paragraph_format.keep_with_next = True
    sig.rows[0].cells[2].paragraphs[0].paragraph_format.keep_with_next = True
    tail = doc.add_paragraph()
    tail.paragraph_format.space_after = tail.paragraph_format.space_before = Pt(0)
    tail.add_run().font.size = Pt(1)

    # ---- footer: page x of y
    fp = rtl(sec.footer.paragraphs[0], align="center")
    text(fp, "صفحة ", size=9)
    field(fp, "PAGE")
    text(fp, " من ", size=9)
    field(fp, "NUMPAGES")

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
