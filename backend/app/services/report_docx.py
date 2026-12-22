"""Builds the 'تحليل استبانة مقرر دراسي' Word report - an exact copy of the faculty's final sample.

Page 1 : logo/header, title, course info table, Part 1 table (questions 1-12)
Page 2 : Part 1 table continued (remaining sections), notes, Part 2 (open questions), signatures
All measurements are in twips (1/20 pt) and match the sample file: text width 10440.
"""
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.document import Document as DocumentType
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Emu, Inches, Pt, Twips

FONT = "Arial"
BLUE, RED, GRAY, BLACK = "0070C0", "C00000", "595959", None
LOGO = Path(__file__).resolve().parent.parent / "assets" / "qa_logo.jpg"
W = 10440                                    # usable text width
PAGE1_QUESTIONS = 12                         # questions that fill page 1; the rest continue on page 2

HEADER_AR = ["جامعـــة بنى ســـويف", "كليــــة الحاسبات و الذكاء الاصطناعى", "وحدة ضمان الجودة (لجنة الاستبيانات)"]
HEADER_EN = ["Beni-Suef University", "Faculty of Computers & Artificial Intelligence", "Quality Assurance Unit"]

# Page 1 table / page 2 table: column widths and font sizes (half-points) taken from the sample
P1 = dict(widths=[580, 5223, 673, 673, 673, 673, 673, 1272], head=16, section=24, body=20, row_height=530, pad=8)
P2 = dict(widths=[714, 3390, 1004, 1004, 1004, 1004, 1004, 1316], head=21, section=26, body=23, row_height=None, pad=0)
INFO_W = [4039, 1761, 2175, 2465]
SIG_W = [4462, 1516, 4462]

# ------------------------------------------------------------------ OOXML schema order
_ORDER = {
    "rPr": "rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish "
           "webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang "
           "eastAsianLayout specVanish oMath",
    "pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs "
           "suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd "
           "snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment "
           "textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange",
    "tcPr": "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark",
    "trPr": "cnfStyle divId gridBefore gridAfter wBefore wAfter cantSplit trHeight tblHeader tblCellSpacing jc hidden",
    "tblPr": "tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd "
             "tblBorders shd tblLayout tblCellMar tblLook",
    "sectPr": "headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType "
              "cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid",
}
_RANK = {tag: {name: i for i, name in enumerate(seq.split())} for tag, seq in _ORDER.items()}


def normalize_order(root):
    """Re-sort the children of every property element into the order the schema requires
    (e.g. w:color must come before w:sz and w:rtl, otherwise some programs ignore it)."""
    for tag, rank in _RANK.items():
        for el in root.iter(qn(f"w:{tag}")):
            kids = list(el)
            kids.sort(key=lambda k: rank.get(k.tag.split("}")[1], 999))
            for k in kids:
                el.remove(k)
            for k in kids:
                el.append(k)


def el(tag, **attrs):
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn(k.replace("_", ":", 1)), str(v))
    return e


# ------------------------------------------------------------------ text helpers
def style_run(run, size=11, bold=False, italic=False, color=None, underline=False, rtl=True):
    rPr = run._r.get_or_add_rPr()
    for ch in list(rPr):
        rPr.remove(ch)
    rPr.append(el("w:rFonts", w_ascii=FONT, w_hAnsi=FONT, w_cs=FONT, w_eastAsia=FONT))
    rPr.append(el("w:b") if bold else el("w:b", w_val="false"))
    if bold:
        rPr.append(el("w:bCs"))
    rPr.append(el("w:i") if italic else el("w:i", w_val="false"))
    if color:
        rPr.append(el("w:color", w_val=color))
    half = int(round(size * 2))
    rPr.append(el("w:sz", w_val=half))
    rPr.append(el("w:szCs", w_val=half))
    rPr.append(el("w:u", w_val="single" if underline else "none"))
    if rtl:
        rPr.append(el("w:rtl"))


def set_ppr(par, *, align=None, before=0, after=0, line=None, line_auto=None, keep_next=False, page_break=False, bidi=True, style=None):
    pPr = par._p.get_or_add_pPr()
    for ch in list(pPr):
        pPr.remove(ch)
    if style:
        pPr.append(el("w:pStyle", w_val=style))
    if keep_next:
        pPr.append(el("w:keepNext"))
    if page_break:
        pPr.append(el("w:pageBreakBefore"))
    if bidi:
        pPr.append(el("w:bidi"))
    sp = el("w:spacing", w_before=before, w_after=after)
    if line:
        sp.set(qn("w:line"), str(line))
        sp.set(qn("w:lineRule"), "exact")
    elif line_auto:
        sp.set(qn("w:line"), str(line_auto))
        sp.set(qn("w:lineRule"), "auto")
    pPr.append(sp)
    if align:
        pPr.append(el("w:jc", w_val=align))


def write(par, value, **kw):
    style_run(par.add_run("" if value is None else str(value)), **kw)
    return par


def add_par(container, runs=(), *, style=None, **ppr):
    """runs: [(text, {run kwargs})]"""
    par = container.add_paragraph(style=style) if style else container.add_paragraph()
    set_ppr(par, style=style, **ppr)
    for value, kw in runs:
        write(par, value, **kw)
    return par


def blank(cell):
    """Empty a cell completely (cell.text = "" leaves a stray empty run behind)."""
    cell.text = ""
    for r in cell.paragraphs[0]._p.findall(qn("w:r")):
        cell.paragraphs[0]._p.remove(r)
    return cell


def fmt(v):
    return f"{v:g}" if isinstance(v, float) else v


# ------------------------------------------------------------------ table helpers
def make_table(doc, widths, rows, *, bordered=True, cell_pad=0):
    t = doc.add_table(rows=rows, cols=len(widths))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    tblPr = t._tbl.tblPr
    for ch in list(tblPr):
        tblPr.remove(ch)
    tblPr.append(el("w:bidiVisual"))
    tblPr.append(el("w:tblW", w_w=sum(widths), w_type="dxa"))
    tblPr.append(el("w:jc", w_val="center"))
    b = el("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b.append(el(f"w:{edge}", w_val="single", w_sz=4, w_space=0, w_color="000000") if bordered else el(f"w:{edge}", w_val="nil"))
    tblPr.append(b)
    tblPr.append(el("w:tblLayout", w_type="fixed"))
    if cell_pad:                                   # only the question tables have extra top/bottom padding
        mar = el("w:tblCellMar")
        for side, v in (("top", cell_pad), ("left", 108), ("bottom", cell_pad), ("right", 108)):
            mar.append(el(f"w:{side}", w_w=v, w_type="dxa"))
        tblPr.append(mar)
    for gc, w in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), widths):
        gc.set(qn("w:w"), str(w))
    for row in t.rows:
        for cell, w in zip(row.cells, widths):
            cell.width = Twips(w)
    return t


def merge(row, start, end, widths):
    cell = row.cells[start].merge(row.cells[end])
    cell.width = Twips(sum(widths[start:end + 1]))
    return cell


def put(cell, value, *, size=10, bold=False, italic=False, color=None, align="center", fill=None, keep_next=False):
    par = blank(cell).paragraphs[0]
    set_ppr(par, align=align if align != "start" else None, keep_next=keep_next)
    write(par, fmt(value) if value is not None else "", size=size, bold=bold, italic=italic, color=color)
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:vAlign")) + tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    if fill:
        tcPr.append(el("w:shd", w_val="clear", w_color="auto", w_fill=fill))
    tcPr.append(el("w:vAlign", w_val="center"))
    return cell


def row_flags(row, *, cant_split=False, height=None, header=False):
    trPr = row._tr.get_or_add_trPr()
    if cant_split:
        trPr.append(el("w:cantSplit"))
    if height:
        trPr.append(el("w:trHeight", w_val=height, w_hRule="atLeast"))
    if header:
        trPr.append(el("w:tblHeader"))


def questions_table(doc, sections, labels, spec, *, overall=None):
    """Part-1 table: two header rows, a yellow row per section, one row per question (+ optional overall row)."""
    widths = spec["widths"]
    n_rows = 2 + sum(1 + len(s["questions"]) for s in sections) + (1 if overall is not None else 0)
    t = make_table(doc, widths, n_rows, cell_pad=spec["pad"])
    h1, h2 = t.rows[0].cells, t.rows[1].cells
    kw = dict(size=spec["head"] / 2, bold=True, fill="D9E2F3")
    put(h1[0].merge(h2[0]), "م", **kw)
    put(h1[1].merge(h2[1]), "السؤال", **kw)
    put(h1[2].merge(h1[1 + len(labels)]), "الاستجابة (%)", **kw)
    put(h1[-1].merge(h2[-1]), "متوسط نسبة الرضا", **kw)
    for i, label in enumerate(labels):
        put(h2[2 + i], label, **kw)
    for r in t.rows[:2]:
        row_flags(r, header=True)
    ri = 2
    for s in sections:
        row = t.rows[ri]
        put(merge(row, 0, len(widths) - 1, widths), s["title"], size=spec["section"] / 2, bold=True, color=RED,
            fill="FFFF00", align="start", keep_next=True)
        row_flags(row, cant_split=True)
        ri += 1
        for x in s["questions"]:
            c = t.rows[ri].cells
            put(c[0], f"{x['no']}.", size=spec["body"] / 2)
            put(c[1], x["text"], size=spec["body"] / 2, align="start")
            for i, o in enumerate(x["options"]):
                put(c[2 + i], o["pct"] if x["answered"] else "—", size=spec["body"] / 2)
            put(c[-1], x["satisfaction"] if x["satisfaction"] is not None else "—", size=spec["body"] / 2, bold=True, color=BLUE)
            row_flags(t.rows[ri], cant_split=True, height=spec["row_height"])
            ri += 1
    if overall is not None:
        row = t.rows[ri]
        put(merge(row, 0, len(widths) - 2, widths), "المتوسط العام لنسبة الرضا عن المقرر", size=spec["body"] / 2, bold=True, fill="F2F2F2")
        put(row.cells[-1], overall if overall is not None else "—", size=spec["body"] / 2, bold=True, color=BLUE, fill="F2F2F2")
        row_flags(row, cant_split=True)
    return t


def split_sections(sections):
    """Sections whose questions fit on page 1 (first PAGE1_QUESTIONS) / the rest."""
    first, count = [], 0
    for i, s in enumerate(sections):
        if count >= PAGE1_QUESTIONS:
            return first, sections[i:]
        first.append(s)
        count += len(s["questions"])
    return first, []


# ------------------------------------------------------------------ the report
def build_report(r: dict) -> bytes:
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = FONT, Pt(11)
    normal.paragraph_format.space_after, normal.paragraph_format.line_spacing = Pt(0), 1.15
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Twips(12240), Twips(15840)
    sec.top_margin, sec.bottom_margin = Twips(450), Twips(620)
    sec.left_margin = sec.right_margin = Twips(900)
    sec.header_distance, sec.footer_distance = Twips(360), Twips(330)

    # ---- logo + faculty header (page 1 only)
    ht = make_table(doc, [4127, 2186, 4127], 1, bordered=False)
    ar, mid, en = ht.rows[0].cells
    for c in (ar, mid, en):
        blank(c)
    for i, line in enumerate(HEADER_AR):
        par = ar.paragraphs[0] if i == 0 else ar.add_paragraph()
        set_ppr(par, align="center")
        write(par, line, size=10, bold=True)
    for i, line in enumerate(HEADER_EN):
        par = en.paragraphs[0] if i == 0 else en.add_paragraph()
        set_ppr(par, align="center", after=200)
        write(par, line, size=10, bold=True)
    set_ppr(mid.paragraphs[0], align="center")
    if LOGO.exists():
        mid.paragraphs[0].add_run().add_picture(str(LOGO), width=Emu(1005840), height=Emu(1005840))
    for c in (ar, mid, en):
        c._tc.get_or_add_tcPr().append(el("w:vAlign", w_val="center"))

    add_par(doc, [], before=0, after=0, line=120)                       # thin spacer under the header
    add_par(doc, [("تحليل استبانة مقرر دراسي", dict(size=22, bold=True, color=BLUE))], align="center")
    sem = r["semester"] if r["semester"].startswith("الفصل") else f"الفصل الدراسي {r['semester']}"
    add_par(doc, [(f"({sem} العام الأكاديمي {r['year']})", dict(size=13, bold=True))], align="center", after=60)
    add_par(doc, [("معلومات عن الاستبانة:", dict(size=12, bold=True, color=BLUE, underline=True))], after=60, keep_next=True)

    # ---- course information table
    rate = f"{r['responses']} ({r['response_rate']}%)" if r["response_rate"] is not None else str(r["responses"])
    code = f"{r['course_name']} ({r['course_code']})" if r["course_code"] else r["course_name"]
    rows = [("اسم المقرر (كود):", code, None, None), ("القسم:", r["department"] or "—", "العام الجامعي:", r["year"]),
            ("البرنامج:", r["program"] or "عام", "الفصل الدراسي:", r["semester"]), ("الفرقة:", r["level"] or "—", None, None),
            ("عدد الطلاب:", r["enrolled"], "عدد الاستجابات (%):", rate),
            ("أسماء أعضاء التدريس في المقرر:", "، ".join(r["instructors"]) or "—", None, None),
            ("أسماء الهيئة المعاونة (إن وجد):", "—", None, None)]
    t = make_table(doc, INFO_W, len(rows))
    for i, (l1, v1, l2, v2) in enumerate(rows):
        c = t.rows[i].cells
        put(c[0], l1, bold=True, fill="F2F2F2")
        if l2 is None:
            put(merge(t.rows[i], 1, 3, INFO_W), v1, bold=True)
        else:
            put(c[1], v1, bold=True)
            put(c[2], l2, bold=True, fill="F2F2F2")
            put(c[3], v2, bold=True)

    # ---- Part 1: two tables (page 1 / page 2) with a page break between them
    add_par(doc, [("الجزء الأول: (أسئلة محددة الإجابات)", dict(size=12, bold=True, color=BLUE, underline=True))],
            before=140, after=120, keep_next=True)
    first = next((x for s in r["sections"] for x in s["questions"]), None)
    labels = [o["text"] for o in first["options"]] if first else ["أوافق بشدة", "أوافق", "صحيح إلى حد ما", "لا أوافق", "لا أوافق بشدة"]
    page1, page2 = split_sections(r["sections"])
    if page2:
        questions_table(doc, page1, labels, P1)
        brk = add_par(doc, [], before=0, after=0, line=20, page_break=True)       # 1pt paragraph that starts page 2
        brk.add_run().font.size = Pt(1)
        questions_table(doc, page2, labels, P2, overall=r["overall"] if r["overall"] is not None else "—")
    else:
        questions_table(doc, page1, labels, P1, overall=r["overall"] if r["overall"] is not None else "—")

    th = r["thresholds"]
    add_par(doc, [(f"* النسبة أقل من {th['low_below']}% تعبر عن عدم الرضا عن مستوى أداء الممارسة، النسبة من {th['low_below']}% "
                   f"إلى {th['excellent_from']}% تعني راضي عن مستوى أداء الممارسة، النسبة من {th['excellent_from']}% إلى 100% "
                   "تعني تحقق الممارسة متحققة بشكل منتظم وبجودة عالية.", dict(size=9))], before=80, after=160)
    if r["responses"] and r["response_rate"] is not None and r["response_rate"] < 30:
        add_par(doc, [("ملاحظة: نسبة الاستجابة منخفضة، ويُفضّل تفسير النتائج بحذر.", dict(size=9, italic=True))], after=120)

    # ---- Part 2
    add_par(doc, [("الجزء الثاني: (أسئلة مفتوحة)", dict(size=12, bold=True, color=BLUE, underline=True))],
            before=140, after=120, keep_next=True)
    for q in r["open_questions"]:
        add_par(doc, [(q["text"], dict(size=12, bold=True, color=RED)), (f"   {q['count']} استجابة", dict(size=9, color=GRAY))],
                before=120, after=40, keep_next=True)
        if q["themes"]:
            add_par(doc, [("أبرز المحاور (تحليل آلي): " + " • ".join(f"{t['label']} ({t['count']})" for t in q["themes"][:4]),
                           dict(size=9, italic=True, color=GRAY))], after=60, keep_next=True)
        for c in q["comments"]:
            add_par(doc, [(c["text"], dict(size=10))], style="List Bullet", after=20)
        if q["none_count"]:
            add_par(doc, [(f"إجابات «لا يوجد» أو «لا شيء»: {q['none_count']}", dict(size=9, italic=True, color=GRAY))], after=40)
        if q["more"]:
            add_par(doc, [(f"و {q['more']} تعليق آخر غير معروض", dict(size=9, italic=True, color=GRAY))], after=40)

    add_par(doc, [("-------- نهاية التحليل -----------", dict(size=11, bold=True))], align="center", before=240, after=200, keep_next=True)
    sig = make_table(doc, SIG_W, 2, bordered=False)
    put(sig.rows[0].cells[0], "مسؤول لجنة الاستبيانات", size=11, bold=True, keep_next=True)
    put(sig.rows[0].cells[2], "منسق لجنة الجودة بالكلية", size=11, bold=True, keep_next=True)
    blank(sig.rows[0].cells[1])
    set_ppr(sig.rows[0].cells[1].paragraphs[0], after=200, bidi=False)   # as in the sample: this empty cell sets the row height
    for c in sig.rows[1].cells:
        put(c, "", size=11)
    row_flags(sig.rows[0], cant_split=True)
    row_flags(sig.rows[1], cant_split=True, height=530)
    add_par(doc, [], before=0, after=0)

    # ---- footer: "صفحة X من Y"
    fp = sec.footer.paragraphs[0]
    set_ppr(fp, align="center", line_auto=240)
    write(fp, "صفحة ", size=9)
    for kind, instr in (("PAGE", None), ("NUMPAGES", None)):
        if kind == "NUMPAGES":
            write(fp, " من ", size=9)
        for part in ("begin", "instr", "end"):
            run = fp.add_run()
            style_run(run, size=9)
            if part == "instr":
                it = el("w:instrText")
                it.set(qn("xml:space"), "preserve")
                it.text = f" {kind} "
                run._r.append(it)
            else:
                run._r.append(el("w:fldChar", w_fldCharType=part))

    # ---- page border: double line, 3pt, 14pt from the page edge, on every page, in front of the text
    sectPr = sec._sectPr
    pgb = el("w:pgBorders", w_zOrder="front", w_display="allPages", w_offsetFrom="page")
    for edge, val in (("top", "thinThickSmallGap"), ("left", "thinThickSmallGap"),
                      ("bottom", "thickThinSmallGap"), ("right", "thickThinSmallGap")):
        pgb.append(el(f"w:{edge}", w_val=val, w_sz=24, w_space=14, w_color="auto"))
    sectPr.append(pgb)

    zoom = doc.settings.element.find(qn("w:zoom"))          # the python-docx template leaves this attribute out
    if zoom is not None and zoom.get(qn("w:percent")) is None:
        zoom.set(qn("w:percent"), "100")
    normalize_order(doc.element)
    normalize_order(sec.footer._element)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
