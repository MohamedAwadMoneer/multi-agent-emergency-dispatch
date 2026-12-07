from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

AR = "Noto Naskh Arabic"; ARH = "Noto Kufi Arabic"; MONO = "DejaVu Sans Mono"

def set_fonts(run, latin, cs):
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts')) or OxmlElement('w:rFonts'); rpr.append(rf)
    for k in ('w:ascii', 'w:hAnsi'): rf.set(qn(k), latin)
    rf.set(qn('w:cs'), cs)
    size = run.font.size.pt if run.font.size else 11.5
    sz = OxmlElement('w:szCs'); sz.set(qn('w:val'), str(int(size * 2))); rpr.append(sz)

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
for m in ('left_margin', 'right_margin'): setattr(sec, m, Cm(2.2))
sec.top_margin = sec.bottom_margin = Cm(2.0)

st = doc.styles['Normal']
st.font.name = AR; st.font.size = Pt(11.5)
st.element.rPr.rFonts.set(qn('w:cs'), AR)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
r = p.add_run("نظام إسعاف متعدد الوكلاء — تجربة الخط العربي مع مصطلح FIPA-ACL و ACO داخل نفس السطر.")
set_fonts(r, AR, AR)
p2 = doc.add_paragraph()
p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
r2 = p2.add_run("عنوان تجريبي بالكوفي")
r2.font.size = Pt(20); r2.font.bold = True
set_fonts(r2, ARH, ARH)
doc.save('probe.docx')
print('saved')
