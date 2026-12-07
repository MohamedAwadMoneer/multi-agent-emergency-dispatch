"""Build the Arabic technical report as DOCX, convert to PDF with LibreOffice.

Two-pass: the first pass measures where each numbered heading lands, the second
writes the table of contents with those page numbers, so the TOC matches the
PDF exactly.
"""
import json, os, subprocess, sys
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement



import re as _re
_LTR_RE = _re.compile(r'(-?\d[\d.,\-]*(?:\s?%)?)')
def _ltr(t):
    """Wrap Latin/number runs in LRI...PDI so bidi keeps "23.9%" in that order."""
    return _LTR_RE.sub(lambda m: "\u2066" + m.group(1) + "\u2069", str(t))

def _start(p):
    """Logical start alignment (right in an RTL paragraph).

    LibreOffice maps w:jc right/left physically even inside a w:bidi paragraph,
    so RIGHT renders flush-left.  w:jc="start" is logical and renders correctly
    in both LibreOffice and Word.
    """
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT      # inserts a well-formed w:jc
    jc = p._p.get_or_add_pPr().find(qn('w:jc'))
    if jc is not None:
        jc.set(qn('w:val'), 'start')
    return p

_DIG = {'1':'A','2':'B','3':'C','4':'D','5':'E','6':'F','7':'G','8':'H','9':'I','0':'J','أ':'X','ب':'Y'}
def marker(number: str) -> str:
    """ASCII-only marker (digits get dropped by the PDF text extractor at 1pt)."""
    return "QQ" + "".join(_DIG.get(c, c) for c in str(number)) + "QQ"

HERE = os.path.dirname(os.path.abspath(__file__))
AR, ARH, LAT, MONO = "Noto Naskh Arabic", "Noto Kufi Arabic", "DejaVu Sans", "DejaVu Sans Mono"
INK, MUTED, TEAL = RGBColor(0x1C, 0x1B, 0x19), RGBColor(0x6B, 0x67, 0x5F), RGBColor(0x0E, 0x5A, 0x57)


def _rpr_fonts(run, size=None, bold=None, color=None):
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.append(rf)
    rf.set(qn('w:ascii'), LAT); rf.set(qn('w:hAnsi'), LAT); rf.set(qn('w:cs'), AR)
    if size:
        run.font.size = Pt(size)
        szcs = OxmlElement('w:szCs'); szcs.set(qn('w:val'), str(int(size * 2))); rpr.append(szcs)
    if bold is not None:
        run.font.bold = bold
        b = OxmlElement('w:bCs')
        if bold: b.set(qn('w:val'), '1')
        rpr.append(b)
    if color is not None:
        run.font.color.rgb = color


def para(doc, text="", size=11.5, bold=False, color=INK, align=WD_ALIGN_PARAGRAPH.RIGHT,
         space_before=0, space_after=6, indent=0, font_cs=AR, line=1.45):
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    bidi = OxmlElement('w:bidi'); pPr.append(bidi)
    if align == WD_ALIGN_PARAGRAPH.RIGHT:
        _start(p)
    else:
        p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line
    if indent:
        p.paragraph_format.right_indent = Cm(indent)
    if text:
        r = p.add_run(_ltr(text))
        _rpr_fonts(r, size, bold, color)
        rf = r._element.rPr.find(qn('w:rFonts')); rf.set(qn('w:cs'), font_cs)
    return p


def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement('w:shd'); sh.set(qn('w:val'), 'clear'); sh.set(qn('w:fill'), hexcolor)
    tcPr.append(sh)


def box(doc, title, lines, fill="E8F1EF", border="0E5A57"):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.RIGHT
    tblPr = t._tbl.tblPr
    bidi = OxmlElement('w:bidiVisual'); tblPr.append(bidi)
    cell = t.rows[0].cells[0]
    shade(cell, fill)
    tbl = cell._tc.getparent().getparent()
    for _tr in tbl.findall(qn('w:tr')):
        _tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
    cell.text = ""
    p = cell.paragraphs[0]
    pPr = p._p.get_or_add_pPr(); pPr.append(OxmlElement('w:bidi'))
    _start(p)
    r = p.add_run(title); _rpr_fonts(r, 11, True, TEAL)
    for line in lines:
        pp = cell.add_paragraph()
        pPr = pp._p.get_or_add_pPr(); pPr.append(OxmlElement('w:bidi'))
        _start(pp)
        pp.paragraph_format.space_after = Pt(3)
        rr = pp.add_run(_ltr(line)); _rpr_fonts(rr, 10.5)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def table(doc, headers, rows, widths=None, caption=None, caption_above=False):
    cap_p = None
    if caption and caption_above:
        cap_p = para(doc, caption, size=9.5, color=MUTED, space_before=6, space_after=2)
        cap_p.paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.RIGHT
    tblPr = t._tbl.tblPr
    tblPr.append(OxmlElement('w:bidiVisual'))
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        pPr = p._p.get_or_add_pPr(); pPr.append(OxmlElement('w:bidi'))
        _start(p)
        r = p.add_run(_ltr(h)); _rpr_fonts(r, 10, True, TEAL)
        shade(hdr[i], "F1EFE9")
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            pPr = p._p.get_or_add_pPr(); pPr.append(OxmlElement('w:bidi'))
            _start(p)
            r = p.add_run(_ltr(val)); _rpr_fonts(r, 10)
    # header repeats on every page the table spans, and no row splits across pages
    trPr = t.rows[0]._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:tblHeader'))
    for row in t.rows:
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement('w:cantSplit'))
    if len(rows) <= 8:
        # short table: keep every row with the next one so it cannot strand a
        # single row at the bottom of a page
        for row in t.rows[:-1]:
            for cell in row.cells:
                for pp in cell.paragraphs:
                    pp.paragraph_format.keep_with_next = True
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    if caption and not caption_above:
        para(doc, caption, size=9.5, color=MUTED, space_before=2, space_after=10)


def heading(doc, text, level=1, number=""):
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr(); pPr.append(OxmlElement('w:bidi'))
    _start(p)
    p.paragraph_format.space_before = Pt(18 if level == 1 else 12)
    p.paragraph_format.space_after = Pt(8 if level == 1 else 6)
    p.paragraph_format.keep_with_next = True
    label = f"{number}  {text}" if number else text
    r = p.add_run(label)
    _rpr_fonts(r, 16 if level == 1 else 12.5, True, INK if level == 1 else TEAL)
    rf = r._element.rPr.find(qn('w:rFonts')); rf.set(qn('w:cs'), ARH)
    if level == 1 and number:
        # white 1pt marker so the page finder can locate this heading exactly
        rm = p.add_run(f" {marker(number)} ")
        _rpr_fonts(rm, 1, color=RGBColor(0xFF,0xFF,0xFF))
    return p


def figure(doc, path, caption, width_cm=15.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    p.add_run().add_picture(path, width=Cm(width_cm))
    para(doc, caption, size=9.5, color=MUTED, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)


def page_break(doc):
    from docx.enum.text import WD_BREAK
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def footer_page_numbers(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fld = OxmlElement('w:fldSimple'); fld.set(qn('w:instr'), 'PAGE')
    run._element.addnext(fld)
    _rpr_fonts(run, 9, False, MUTED)


def build(blocks, toc_pages=None, out="report.docx"):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    st = doc.styles['Normal']
    st.font.name = LAT; st.font.size = Pt(11.5)
    st.element.rPr.rFonts.set(qn('w:cs'), AR)
    footer_page_numbers(sec)

    # ---- title page
    for _ in range(5):
        para(doc, "", space_after=0)
    para(doc, "نظام إسعاف متعدد الوكلاء", size=30, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font_cs=ARH, space_after=10)
    para(doc, "توجيه ديناميكي للإسعاف والمستشفيات على خريطة المنصورة", size=15, color=TEAL,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    para(doc, "Multi-Agent Emergency Dispatch System", size=13, color=MUTED,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=40)
    para(doc, "مقرر الأنظمة القائمة على الوكلاء · Agent-Based Systems", size=11.5, color=MUTED,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
    para(doc, "دور الفريق: معمارية النظام · الوكيل النفعي (utility agent) · التكامل", size=11.5,
         color=MUTED, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=60)
    para(doc, "هذا التقرير هو الرفيق المكتوب للفيديو التعليمي: نفس ترتيب الفصول، بتفصيل أعمق.",
         size=10.5, color=MUTED, align=WD_ALIGN_PARAGRAPH.CENTER)
    page_break(doc)

    # ---- table of contents (literal, filled on the second pass)
    para(doc, "المحتويات", size=18, bold=True, font_cs=ARH, space_after=12)
    toc_items = [b for b in blocks if b[0] == 'h1']
    for title, num in [(b[1], b[2]) for b in toc_items]:
        p = doc.add_paragraph()
        pPr = p._p.get_or_add_pPr(); pPr.append(OxmlElement('w:bidi'))
        _start(p)
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.tab_stops.add_tab_stop(Cm(0.5), WD_TAB_ALIGNMENT.LEFT, WD_TAB_LEADER.DOTS)
        page = (toc_pages or {}).get(num, "")
        r = p.add_run(f"{num}  {title}")
        _rpr_fonts(r, 11.5)
        r2 = p.add_run(f"\t{page}")
        _rpr_fonts(r2, 11.5, True)
    page_break(doc)

    for block in blocks:
        kind = block[0]
        if kind == 'h1': heading(doc, block[1], 1, block[2])
        elif kind == 'h2': heading(doc, block[1], 2, block[2])
        elif kind == 'p': para(doc, block[1])
        elif kind == 'bullets':
            for item in block[1]:
                p = para(doc, "•  " + item, indent=0.4, space_after=4)
        elif kind == 'pre': box(doc, block[1], block[2])
        elif kind == 'crib': box(doc, block[1], block[2], fill="FBF1E6", border="B25E09")
        elif kind == 'table': table(doc, block[1], block[2], block[3] if len(block) > 3 else None,
                                    block[4] if len(block) > 4 else None,
                                    block[5] if len(block) > 5 else False)
        elif kind == 'figure': figure(doc, block[1], block[2])
        elif kind == 'pagebreak': page_break(doc)
        elif kind == 'note':
            _p = para(doc, block[1], size=10, color=MUTED)
            _p.paragraph_format.keep_together = True
    doc.save(os.path.join(HERE, out))
    return out


def to_pdf(docx_name):
    subprocess.run(['soffice', '--headless', '--convert-to', 'pdf', '--outdir', HERE,
                    os.path.join(HERE, docx_name)], check=True, capture_output=True)
    return docx_name.replace('.docx', '.pdf')


def find_pages(pdf, headings):
    """Return {number: page} by looking for each heading's text in the PDF pages."""
    txt = subprocess.run(['pdftotext', '-layout', os.path.join(HERE, pdf), '-'],
                         capture_output=True, text=True, check=True).stdout
    pages = txt.split('\f')
    out = {}
    for num, title in headings:
        needle = title.split('·')[0].strip()[:22]
        for i, page in enumerate(pages, 1):
            if needle and needle in page:
                out[num] = i
                break
    return out
