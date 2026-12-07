# -*- coding: utf-8 -*-
"""Builds the Arabic (RTL) v2 concept document - for approval before coding."""
import os
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "ملف_الفكرة_v2.docx")

NAVY = RGBColor(0x0F, 0x2B, 0x46)
ACCENT = RGBColor(0x0B, 0x63, 0x8F)
GREY = RGBColor(0x55, 0x5F, 0x6B)
RED = RGBColor(0xA8, 0x2C, 0x2C)

doc = Document()
sec = doc.sections[0]
sec.left_margin = Inches(0.8)
sec.right_margin = Inches(0.8)
sec.top_margin = Inches(0.7)
sec.bottom_margin = Inches(0.7)

sectPr = sec._sectPr
sectPr.append(OxmlElement("w:bidi"))

style = doc.styles["Normal"]
style.font.name = "Arial"
style.font.size = Pt(11)
rpr = style.element.get_or_add_rPr()
rfonts = rpr.find(qn("w:rFonts"))
if rfonts is None:
    rfonts = OxmlElement("w:rFonts")
    rpr.append(rfonts)
for attr in ("w:ascii", "w:hAnsi", "w:cs"):
    rfonts.set(qn(attr), "Arial")
style.paragraph_format.space_after = Pt(6)
style.paragraph_format.line_spacing = 1.25


def rtl(par, align=WD_ALIGN_PARAGRAPH.RIGHT):
    pPr = par._p.get_or_add_pPr()
    pPr.append(OxmlElement("w:bidi"))
    par.alignment = align
    for run in par.runs:
        rPr = run._element.get_or_add_rPr()
        rPr.append(OxmlElement("w:rtl"))
    return par


def para(text="", size=11, bold=False, color=None, align=WD_ALIGN_PARAGRAPH.RIGHT,
         space_before=0, space_after=6, italic=False):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.name = "Arial"
    if color is not None:
        run.font.color.rgb = color
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    return rtl(p, align)


_H1_COUNT = [0]


def h1(text):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(16)
    run.font.color.rgb = NAVY
    run.font.name = "Arial"
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(8)
    rtl(p)
    pPr = p._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:color"), "0B638F")
    pbdr.append(bottom)
    pPr.append(pbdr)
    _H1_COUNT[0] += 1
    p.paragraph_format.keep_with_next = True
    return p


def h2(text):
    return para(text, size=12.5, bold=True, color=ACCENT, space_before=10, space_after=4)


def bullet(text, size=10.5):
    p = doc.add_paragraph(style="List Bullet")
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.font.name = "Arial"
    p.paragraph_format.space_after = Pt(3)
    return rtl(p)


_NUM = {"id": None}


def _restart_numbering():
    numbering = doc.part.numbering_part.element
    base_num_id = None
    for num in numbering.findall(qn("w:num")):
        base_num_id = num.get(qn("w:numId"))
    abstract_id = None
    for num in numbering.findall(qn("w:num")):
        if num.get(qn("w:numId")) == base_num_id:
            abstract_id = num.find(qn("w:abstractNumId")).get(qn("w:val"))
    new_id = str(int(base_num_id) + 100 + len(numbering.findall(qn("w:num"))))
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), new_id)
    abstract = OxmlElement("w:abstractNumId")
    abstract.set(qn("w:val"), abstract_id)
    num.append(abstract)
    override = OxmlElement("w:lvlOverride")
    override.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:startOverride")
    start.set(qn("w:val"), "1")
    override.append(start)
    num.append(override)
    numbering.append(num)
    _NUM["id"] = new_id


def numbered(text, size=10.5):
    if _NUM["id"] is None:
        _restart_numbering()
    p = doc.add_paragraph(style="List Number")
    pPr = p._p.get_or_add_pPr()
    numPr = OxmlElement("w:numPr")
    ilvl = OxmlElement("w:ilvl"); ilvl.set(qn("w:val"), "0")
    numId = OxmlElement("w:numId"); numId.set(qn("w:val"), _NUM["id"])
    numPr.append(ilvl); numPr.append(numId)
    pPr.append(numPr)
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.font.name = "Arial"
    p.paragraph_format.space_after = Pt(3)
    return rtl(p)


def reset_numbering():
    _NUM["id"] = None


def table(headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t._tbl.tblPr.append(OxmlElement("w:bidiVisual"))
    for i, htext in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        run = p.add_run(htext)
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.name = "Arial"
        rtl(p, WD_ALIGN_PARAGRAPH.CENTER)
    header_tr = t.rows[0]._tr
    trPr = header_tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))
    for row in rows:
        new_row = t.add_row()
        new_row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        cells = new_row.cells
        for i, value in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            run = p.add_run(str(value))
            run.font.size = Pt(9.5)
            run.font.name = "Arial"
            rtl(p, WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# --------------------------------------------------------------------- cover
title = doc.add_paragraph()
run = title.add_run("مشروع التوجيه الديناميكي لسيارات الإسعاف والمستشفيات")
run.bold = True
run.font.size = Pt(23)
run.font.color.rgb = NAVY
run.font.name = "Arial"
title.paragraph_format.space_before = Pt(30)
rtl(title, WD_ALIGN_PARAGRAPH.CENTER)

sub = doc.add_paragraph()
run = sub.add_run("نظام متعدد الوكلاء — Agent-Based Systems")
run.font.size = Pt(14)
run.font.color.rgb = ACCENT
run.font.name = "Arial"
rtl(sub, WD_ALIGN_PARAGRAPH.CENTER)

sub2 = doc.add_paragraph()
run = sub2.add_run("الإصدار الثاني (v2) — ملف الفكرة بعد التحديث")
run.font.size = Pt(15)
run.bold = True
run.font.color.rgb = NAVY
run.font.name = "Arial"
sub2.paragraph_format.space_before = Pt(14)
rtl(sub2, WD_ALIGN_PARAGRAPH.CENTER)

sub3 = doc.add_paragraph()
run = sub3.add_run("للمراجعة والموافقة قبل التنفيذ")
run.font.size = Pt(12)
run.font.color.rgb = GREY
run.font.name = "Arial"
sub3.paragraph_format.space_after = Pt(20)
rtl(sub3, WD_ALIGN_PARAGRAPH.CENTER)

para("الدور: System Architecture · Utility Agent · Integration",
     size=10, color=GREY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=22)

para(
    "الملف ده مش تقرير كود. ده شرح الفكرة الجديدة كاملة: إيه اللي بيتغير عن النسخة "
    "اللي الدكتور وافق عليها، وليه، وشكل النظام بعد التغيير. اقرأه ووافق عليه الأول، "
    "وبعدها نبدأ ننفذ. مفيش سطر كود اتكتب على الأساس ده لسه.",
    size=11, color=GREY,
)
doc.add_page_break()

# ----------------------------------------------------------------- section 1
h1("أولاً: الفكرة الجديدة في نص صفحة")
para(
    "النسخة الأولى (v1) كانت خريطة مدينة افتراضية: ٢٠ عقدة و٤ مستشفيات وهمية، "
    "وأنت اللي بتختار مكان البلاغ والتخصص والأولوية من قوايم جاهزة. "
    "النسخة التانية (v2) بتخلي النظام يستقبل بلاغ حقيقي بالشكل اللي بيوصل فعلاً:"
)
bullet("تدوس على خريطة المنصورة الحقيقية (أو تختار معلم من ليستة جاهزة).")
bullet("تكتب وصف الحالة بالعربي، ومعاه السن، وهل فيه نزيف، وهل المريض فاقد الوعي.")
bullet(
    "وكيل رابع اسمه TriageAgent يقرأ الكلام ده ويحوّله لملف منظم: التخصص المطلوب، "
    "والأولوية (CRITICAL / HIGH / MEDIUM)، وسبب مختار بالكلمات اللي قرواها."
)
bullet(
    "الـ AmbulanceAgent يستقبل الملف ده برسالة FIPA ACL، ويكمّل بنفس الـ Contract Net "
    "ونفس الـ ACO ونفس دالة المنفعة اللي اتعملوا قبل كده، من غير أي تغيير في جوهرهم."
)
bullet(
    "وكل تشغيل بيحصل فيه عائق مفاجئ عشوائي (طريق بيتقفل أو زحمة بتزيد) بـ seed "
    "مختلف، فكل demo غير التانية، بس قابلة للتكرار لو حد طلب نفس الـ seed."
)
para(
    "الخلاصة: نفس النظام، بس المدخل بقى حقيقي والذكاء بقى موزّع على أربع وكلاء بدل تلاتة.",
    bold=True, space_before=4,
)

# ----------------------------------------------------------------- section 2
h1("ثانياً: ليه بنعمل التحديث ده")
para("أربع أسباب، وكلها عملية ومتعلقة بالمناقشة مش بالشكل:")
table(
    ["السبب", "يعني إيه في المناقشة"],
    [
        ["خريطة حقيقية",
         "لما الدكتور يشوف شارع يعرفه والمسار بيمشي عليه، يبقى ده نظام بيتعامل مع "
         "دنيا حقيقية، مش grid مرسوم على ورقة."],
        ["إدخال مريض حر",
         "النظام بقى بياخد قرار من معلومة غير منظمة (كلام)، وده الفرق بين multi-agent "
         "system وبين solver بيحسب أقصر طريق."],
        ["وكيل رابع للترياج",
         "ده بيوضح مفهوم تقسيم المسؤولية: كل وكيل مسؤول عن قرار واحد، والنظام كله "
         "بيتعاون. وده بالظبط موضوع المادة."],
        ["عوائق عشوائية",
         "كل تشغيل مختلف، فمحدش يقدر يقول إن الأرقام محفوظة أو إن الـ demo مترتب. "
         "وفي نفس الوقت نفس الـ seed بيرجع نفس النتيجة، فالنتايج قابلة للتكرار."],
    ],
)

# ----------------------------------------------------------------- section 3
h1("ثالثاً: اللي اتغير وليه — في جدول واحد")
table(
    ["العنصر", "الإصدار الأول (v1)", "الإصدار الثاني (v2)", "ليه"],
    [
        ["الخريطة", "٢٠ عقدة على grid افتراضي", "خريطة المنصورة الحقيقية: من ٤٠ لـ ٦٠ عقدة ومن ٦٠ لـ ٩٠ طريق",
         "مصداقية + شكل طرق حقيقي"],
        ["المستشفيات", "٤ مستشفيات وهمية", "٥ مستشفيات حقيقية بأسمائها",
         "الدكتور يعرفها بالاسم"],
        ["مكان البلاغ", "dropdown بأرقام N0..N19", "click على الخريطة + ليستة معالم",
         "أسرع في الديمو وأوضح"],
        ["التخصص والأولوية", "المشغّل بيختارهم", "TriageAgent يستنتجهم من وصف الحالة",
         "النظام بيفكر مش بس بيحسب"],
        ["عدد الوكلاء", "٣", "٤ (بإضافة TriageAgent)", "فصل قرار الترياج عن قرار التوجيه"],
        ["العوائق", "ثابتة في السيناريوهات", "ثابتة + عوائق عشوائية بـ seed",
         "كل تشغيل مختلف وقابل للتكرار"],
        ["الـ CNP والـ ACO والـ Utility", "زي ما هم", "زي ما هم بالحرف",
         "الإضافة بتركب على النظام مش بتستبدله"],
    ],
)

# ----------------------------------------------------------------- section 4
h1("رابعاً: الخريطة الحقيقية — المنصورة")
h2("المنطقة")
para(
    "منطقة مركزية حوالي من ٣ لـ ٤ كم حوالين مجمع مستشفيات جامعة المنصورة، وبتضم كمان "
    "المستشفى الدولي في الجنوب الشرقي. الحدود التقريبية: من خط عرض ٣١.٠٢٨ لـ ٣١.٠٤٩، "
    "ومن خط طول ٣١.٣٥٤ لـ ٣١.٣٩٦. المساحة دي فيها كل المستشفيات الخمسة والشوارع "
    "الرئيسية اللي بتوصل بينهم."
)
para(
    "المصدر OpenStreetMap، والترخيص ODbL، والكريدت مكتوب في التقرير وفي ملف "
    "الـ README وفي أسفل الخريطة في الواجهة."
)

h2("إزاي بنبسّط الخريطة (ده أهم جزء تقني في الموضوع ده)")
para(
    "خريطة OSM للمنطقة دي فيها آلاف الـ ways ومئات الكيلومترات. الـ ACO بـ ٢٥ نملة "
    "و٣٠ تكرار على graph بالحجم ده هيبقى بطيء جداً، و Dijkstra هيسحقنا في المناقشة. "
    "فبنعمل تبسيط بأربع خطوات، وكلها مكتوبة في سكربت واحد:"
)
reset_numbering()
numbered("ناخد الطرق الممهدة بس: primary, secondary, tertiary, residential, unclassified. "
         "الـ footway والـ steps والـ service بنستبعدهم.")
numbered("نحوّل الـ ways لـ graph: كل تقاطع أو نهاية طريق بيبقى عقدة، وكل جزء بين "
         "عقدتين بيبقى ضلع طوله محسوب بالمتر (haversine).")
numbered("نشيل كل عقدة ليها جارين بس (degree = 2) وندمج الضلعين في ضلع واحد، "
         "فيفضل بس التقاطعات الحقيقية.")
numbered("نختار أهم ٥٠ تقاطع تقريباً: ترتيب حسب betweenness centrality (أهم الطرق في "
         "الشبكة) مع شرط إن أي تقاطعين مختارين يبقوا بعيدين عن بعض ٣٠٠ متر على الأقل، "
         "عشان الخريطة تفضل موزعة مش متكدسة في حتة.")
numbered("نوصل التقاطعات المختارة ببعضها بأقصر مسار في الشبكة الأصلية، فالضلع بيحمل "
         "شكل الطريق الحقيقي (geometry) مش خط مستقيم.")
para(
    "الناتج: من ٤٠ لـ ٦٠ عقدة ومن ٦٠ لـ ٩٠ طريق، بإحداثيات حقيقية وشكل طرق حقيقي، وحجم يسمح "
    "للـ ACO يشتغل في أجزاء من الثانية."
)

h2("الـ snapshot الثابت (offline)")
para(
    "التبسيط بيحصل مرة واحدة بس، والناتج بيتحفظ في ملف JSON جوه المشروع "
    "(backend/data/mansoura_map.json). التطبيق بيقرأ الملف ده على طول، فالديمو "
    "بيشتغل من غير إنترنت خالص — وده مهم جداً في قاعة المناقشة."
)
table(
    ["اللي جوه الملف", "بيستخدمه مين"],
    [
        ["nodes: id, lat, lon, x, y", "الخريطة في الواجهة والـ environment"],
        ["edges: u, v, length_m, road_class, base_time, geometry", "الـ ACO والـ Dijkstra والرسم"],
        ["hospitals: الاسم، التخصصات، الأسرّة، وقت الانتظار، العقدة", "الـ HospitalAgent والـ utility"],
        ["landmarks: ٦ معالم بأسماء حقيقية", "ليستة اختيار المكان"],
        ["meta: المصدر، الترخيص، التاريخ، عدد العقد", "التقرير والـ README"],
    ],
)
para(
    "وقت الطريق (base_time) بيتحسب من طول الطريق وسرعة حسب نوعه: ٢٥ كم/س في الطرق "
    "السكنية residential، و٣٥ في tertiary، و٤٠ في secondary، و٥٠ في primary. "
    "يعني الطريق الحقيقي الطويل بياخد وقت أطول بشكل منطقي، مش رقم عشوائي.",
    size=10,
)

h2("المستشفيات الخمسة")
table(
    ["الكود", "المستشفى", "التخصصات", "أسرّة متاحة", "إجمالي الأسرّة", "الانتظار"],
    [
        ["H1", "مستشفى المنصورة الجامعي", "Trauma · ICU · General", "٦", "١٢", "٦ دقايق"],
        ["H2", "مستشفى الطوارئ", "Trauma · ICU", "٤", "٨", "٣ دقايق"],
        ["H3", "مستشفى دكتور أحمد ماهر", "Cardio · General · ICU", "٥", "١٠", "٨ دقايق"],
        ["H4", "مستشفى المنصورة الدولي", "General · Cardio · Trauma", "٧", "٩", "٤ دقايق"],
        ["H5", "مستشفى الأطفال الجامعي", "General · ICU", "٣", "٧", "٥ دقايق"],
    ],
)
para(
    "لازم نقولها صريح في التقرير وفي المناقشة: الإحداثيات من OpenStreetMap حقيقية، لكن "
    "أعداد الأسرّة والتخصصات وأوقات الانتظار بيانات مجهّزة للسيناريو (curated) ومش "
    "متوصلة بأي نظام مستشفى. ده مكتوب في الكود نفسه كـ comment وفي الـ README.",
    size=10,
)
para(
    "استثناء واحد: إحداثيات مستشفى دكتور أحمد ماهر مش موجودة في OSM باسمها، فحطيناها "
    "على شارع أحمد ماهر وثبّتناها على أقرب تقاطع. مكتوبة في الملف كـ "
    "coord_note = approximate. لو حد سأل، الإجابة جاهزة.",
    size=10, color=GREY,
)

h2("ليستة المعالم (fallback)")
para(
    "عشان الديمو مايبقاش معتمد على دقة ضغطة بالماوس على بروجيكتور، جنب الخريطة ليستة "
    "معالم حقيقية بتختار منها: بوابة الجامعة، ستاد المنصورة، المشاية، كورنيش النيل، "
    "كوبري سندوب، وشارع الجمهورية في وسط البلد. الاختيار من الليستة بيحرّك نفس المؤشر "
    "على الخريطة."
)

# ----------------------------------------------------------------- section 5
h1("خامساً: إدخال المريض — الشكل اللي هيبقى على الشاشة")
para("ثلاث خطوات بالترتيب، وكل خطوة واضحة لوحدها:")
reset_numbering()
numbered("حدد المكان: تدوس على أي عقدة في الخريطة، أو تختار معلم من الليستة. "
         "العقدة المختارة بتظهر بإطار أحمر ومكتوب جنبها اسم أقرب معلم ليها.")
numbered("اوصف الحالة: خانة نص عربي (RTL) + السن + نزيف (نعم/لا) + فاقد الوعي (نعم/لا). "
         "الخانات المنظمة دي مش زينة: النص لوحده هش، والثلاث خانات دول بيقفلوا ٨٠٪ من "
         "الحالات اللي بتفرق في الأولوية.")
numbered("راجع اللي النظام فهمه، وبعدها ابعت: كارت الترياج بيظهر قبل ما الإسعاف تتحرك.")

h2("كارت الترياج — إيه اللي بيتعرض بالظبط")
table(
    ["اللي بيتعرض", "مثال"],
    [
        ["التخصص المطلوب", "Trauma"],
        ["الأولوية", "CRITICAL"],
        ["سطر السبب", "نزيف + فاقد الوعي → CRITICAL"],
        ["الكلمات اللي اتقرت من النص", "حادث · تصادم · نزيف"],
        ["السن وأثره", "السن ٧٢ → رفع الأولوية درجة"],
    ],
)
para(
    "والأولوية قابلة للتعديل بإيدك بعد ما الترياج يطلعها. لو النظام قال HIGH وأنت شايف "
    "إنها CRITICAL، بتغيّرها في نفس الكارت قبل ما تبعت، والـ AmbulanceAgent بياخد "
    "القيمة النهائية اللي أنت موافق عليها."
)
para(
    "ليه بنعرض السبب مش النتيجة بس؟ لأن النظام اللي بيغلط ويقول السبب بيبان إنه اجتهد، "
    "والنظام اللي بيغلط ويسكت بيبان بايظ. ولما الكلمة اللي اتقرت تبان قدام الدكتور، "
    "بيقدر يقول «آه، دي فعلاً حالة قلب» أو يصححها بضغطة.",
    bold=False,
)

# ----------------------------------------------------------------- section 6
h1("سادساً: TriageAgent — الوكيل الرابع")
h2("دوره")
para(
    "بيستقبل الحالة من الواجهة (نص + سن + نزيف + وعي)، ويطلع ملف منظم: التخصص، "
    "الأولوية، والسبب. وبعدها بيبعت الملف ده للـ AmbulanceAgent برسالة FIPA ACL من نوع "
    "request. الـ AmbulanceAgent هو اللي بيكمّل: بيسأل المستشفيات (CNP)، ويقيّم العروض "
    "بدالة المنفعة، ويحسب المسار بالـ ACO."
)
para(
    "الطريقة rule-based بالكامل: قاموس كلمات مفتاحية لكل تخصص، وقواعد للأولوية. "
    "مفيش machine learning ولا model ولا تدريب. بنقولها قبل ما حد يسأل، لأن ده اختيار "
    "مقصود: النظام لازم يكون مفهوم وقابل للتفسير، وكل قرار لازم يتشرح في جملة.",
    bold=True,
)

h2("قواعد التخصص")
table(
    ["التخصص", "كلمات مفتاحية (أمثلة)"],
    [
        ["Trauma", "حادث · تصادم · كسر · جرح · نزيف · سقوط · حرق · عضة · دهس"],
        ["Cardio", "قلب · صدر · ضغط · جلطة · نبض · خفقان · إغماءة قلبية"],
        ["ICU", "تنفس · غيبوبة · إغماء · تشنج · مش بيتنفس · حالة حرجة · اختناق"],
        ["General", "أي حالة تانية (fallback) — زي مغص شديد أو حرارة عالية"],
    ],
)
para(
    "لو النص فيه كلمات من أكتر من تخصص، بناخد التخصص اللي كلماته أكتر، ولو التعادل، "
    "الترتيب: Trauma ثم ICU ثم Cardio ثم General. ولو مفيش أي كلمة معروفة، "
    "General مع سبب واضح: «مفيش كلمات مفتاحية، اتجهنا لـ General».",
    size=10,
)

h2("قواعد الأولوية")
table(
    ["الأولوية", "إمتى"],
    [
        ["CRITICAL", "نزيف = نعم، أو فاقد الوعي = نعم، أو كلمة من: غيبوبة · مش بيتنفس · "
                     "حالة حرجة · تشنج · اختناق"],
        ["HIGH", "ألم شديد · كسر · حرق · جرح عميق · تصادم، أو أي حالة والسن ≥ ٦٥ أو ≤ ٥"],
        ["MEDIUM", "أي حالة مستقرة تانية"],
    ],
)
para(
    "السن مش بيحدد الأولوية لوحده، هو بيرفعها درجة واحدة لما الحالة تكون على الحد. "
    "يعني طفل ٣ سنين عنده حرارة عالية → HIGH مش MEDIUM. القاعدة دي بتتكتب في الكود "
    "وفي التقرير، وبتتشرح في جملة واحدة.",
    size=10,
)

h2("الرسالة في الـ FIPA ACL")
table(
    ["من", "إلى", "Performative", "اللي جوه الرسالة"],
    [
        ["TriageAgent", "Ambulance_1", "request",
         "case: specialty, priority, rationale, signals, age, bleeding, unconscious, node"],
        ["Ambulance_1", "TriageAgent", "inform",
         "accepted: true, conversation_id — تأكيد إن الحالة اتستلمت وبدأ التوجيه"],
        ["Ambulance_1", "ALL_HOSPITALS", "query", "زي v1 بالحرف (cfp)"],
    ],
)
para(
    "الـ conversation_id واحد للرحلة كلها، فأي حد يفتح الـ FIPA log بيشوف الحوار كامل: "
    "الترياج، وبعده الـ CNP، وبعده قرارات إعادة التوجيه. وده اللي بيخلي الـ log نفسه "
    "دليل في المناقشة.",
    size=10,
)

h2("ليه وكيل منفصل مش دالة جوه الـ Ambulance")
bullet("كل وكيل مسؤول عن قرار واحد، وده تعريف الـ MAS اللي في المادة.")
bullet("لو الترياج اتغير بعدين (قواعد أكتر، أو حتى model حقيقي)، الـ Ambulance مش هيتلمس.")
bullet("في المناقشة، لما الدكتور يسأل «فين الذكاء؟» — الإجابة إن الذكاء موزّع: "
       "وكيل بيقرأ، ووكيل بيوجّه، ووكيل بيراقب الطرق، وخمسة بيقدّموا عروض.")

# ----------------------------------------------------------------- section 7
h1("سابعاً: العوائق المفاجئة العشوائية")
para(
    "كل تشغيل بيبدأ بـ seed. الـ seed بيحدد حدث أو حدثين عشوائيين في خطوات عشوائية "
    "(من ٣ لـ ٨)، من تلات أنواع:"
)
table(
    ["النوع", "بيحصل إيه", "مين بيعرف"],
    [
        ["road_closed", "طريق على المسار الحالي بيتقفل", "TrafficAgent يبعت inform → الـ Ambulance يعيد التخطيط"],
        ["traffic_spike", "زحمة بتزيد على طرق وسط البلد (٣.٥×)", "نفس المسار"],
        ["hospital_full", "المستشفى المختارة أسرّتها بتخلص", "HospitalAgent يبعت inform → الـ CNP يتفتح تاني"],
    ],
)
para(
    "شرط مهم: مش بنقفل طريق إلا لو فيه مسار بديل (بنتحقق بـ Dijkstra قبل ما نقفل). "
    "الهدف إن النظام يتحدى، مش إنه يتقفل في وشه."
)
para(
    "وفي المناقشة، لما حد يقول «ده مترتب؟» — الجواب: «كل run بـ seed مختلف، والأرقام "
    "اللي في التقرير من ٥ seeds مكتوبة. لو عايز نفس النتيجة، نفس الـ seed بيرجّعها.»",
    size=10,
)

# ----------------------------------------------------------------- section 8
h1("ثامناً: شكل النظام بعد التعديل")
h2("الوكلاء")
table(
    ["الوكيل", "مسؤوليته", "بيتكلم مع مين"],
    [
        ["TriageAgent", "يحوّل وصف الحالة لملف منظم (تخصص + أولوية + سبب)",
         "Ambulance_1 (request)"],
        ["AmbulanceAgent", "قرار المستشفى (utility) + المسار (ACO) + إعادة التخطيط",
         "المستشفيات، TrafficAgent، TriageAgent"],
        ["TrafficAgent", "يملك تغييرات الطرق ويبلّغ عنها", "Ambulance_1 (inform)"],
        ["HospitalAgent (٥ وكلاء)", "يعرض أو يرفض، ويحجز السرير، ويبلّغ لو امتلأ",
         "Ambulance_1 (propose / refuse / inform)"],
    ],
)

h2("تسلسل الرسائل من أول ضغطة لآخر وصول")
reset_numbering()
numbered("الواجهة → POST /api/sim/triage: النص + السن + نزيف + وعي + العقدة.")
numbered("TriageAgent → Ambulance_1: request وفيها الملف المنظم.")
numbered("Ambulance_1 → ALL_HOSPITALS: query (cfp) بنفس شكل v1.")
numbered("كل مستشفى → Ambulance_1: propose، أو refuse لو مفيش سرير.")
numbered("Ambulance_1: يحسب ETA بالـ ACO لكل عرض، ويقيّم بـ utility حسب الأولوية.")
numbered("Ambulance_1 → المستشفى المختارة: agree (حجز سرير)، ويبدأ التحرك.")
numbered("TrafficAgent → Ambulance_1: inform عند أي عائق → إعادة تخطيط فورية بـ ACO.")
numbered("Ambulance_1 → arrived: الأرقام النهائية تظهر في تبويب Performance.")

h2("اللي بيتغير في الـ API")
table(
    ["Endpoint", "الحالة"],
    [
        ["POST /api/sim/triage", "جديد — يرجّع نتيجة الترياج قبل التحرك"],
        ["POST /api/sim/init", "بيزيد case_text و age و bleeding و unconscious و seed"],
        ["GET /api/map", "جديد — بيانات الخريطة والمعالم والمستشفيات"],
        ["باقي الـ endpoints", "زي ما هي بالحرف"],
    ],
)

# ----------------------------------------------------------------- section 9
h1("تاسعاً: إزاي v2 بيركب على مواضيع الكورس")
table(
    ["الموضوع", "إزاي v2 بيغطيه"],
    [
        ["PEAS",
         "Environment بقى حقيقي وpartially observable وdynamic وstochastic (العوائق "
         "العشوائية). ده أقوى مثال على إن البيئة مش ثابتة."],
        ["ODESDA / أنواع الوكلاء",
         "TriageAgent = simple reflex agent (condition-action rules) بشكل صريح. "
         "AmbulanceAgent = goal-based + utility-based + BDI. يعني النظام فيه نوعين "
         "مختلفين من الوكلاء، وده اللي بيوضح إنك فاهم التصنيف مش حافظه."],
        ["FIPA ACL",
         "رسالة request جديدة بنفس الـ ontology ونفس الحقول السبعة، ونفس التحقق "
         "بـ Pydantic. البروتوكول واحد، والمحتوى هو اللي اتغير."],
        ["Contract Net",
         "زي ما هو: cfp → propose/refuse → award → agree. الفرق إن الـ cfp بقى فيه "
         "specialty جاي من الترياج بدل ما يكون مكتوب بإيد المشغّل."],
        ["ACO",
         "نفس المعاملات بالحرف (alpha 1.0, beta 2.5, rho 0.4, Q 100, 25 نملة, ٣٠ تكرار) "
         "ونفس Max-Min deviation. اللي اتغير حجم الـ graph."],
        ["Utility",
         "نفس الأوزان حسب الأولوية. اللي اتغير إن الأولوية بقت قرار النظام، ولسه "
         "قابلة للتصحيح بإيد المشغّل."],
        ["التقييم (ACO vs Dijkstra)",
         "إعادة تشغيل كاملة على الخريطة الجديدة بنفس المنهجية: ٥ seeds على ٣ سيناريوهات، "
         "والأرقام الحقيقية تتحط في التقرير زي ما هي، حتى لو مش لصالح الـ ACO."],
    ],
)

# ----------------------------------------------------------------- section 10
h1("عاشراً: التكلفة — إيه اللي بيخسره المشروع من التحديث ده")
para("التحديث ده مش مجاني، ودي التكلفة الحقيقية قبل ما تبدأ:")
table(
    ["البند", "v1", "v2 (متوقع)", "الأثر"],
    [
        ["حجم الـ graph", "٢٠ عقدة و٣٤ طريق", "من ٤٠ لـ ٦٠ عقدة و ٦٠ لـ ٩٠ طريق",
         "ACO أبطأ، والـ demo محتاج خطوة كل ٠.٩ ثانية زي ما هي"],
        ["زمن تشغيل الـ ACO", "حوالي ١٢ مللي ثانية للمسار", "متوقع من ٢٥ لـ ٤٠ مللي ثانية",
         "لسه مقبول للديمو، بس Dijkstra هيفضل أسرع بمرات"],
        ["عدد الوكلاء", "٣", "٤ وكلاء و٥ مستشفيات",
         "الـ CNP فيه عروض أكتر، والـ utility table أطول"],
        ["الاختبارات", "٢٤ تست", "متوقع ٣٥+",
         "تستات للترياج + سلامة الخريطة + العوائق العشوائية"],
        ["الشرح في المناقشة", "أبسط", "أطول بشوية",
         "عندك قسم جاهز اسمه «اللي اتغير وليه» تشرح منه"],
    ],
)
para(
    "نقطة الأمانة الأساسية: الـ ACO على graph ثابت مش أسرع من Dijkstra، وده ما اتغيرش. "
    "اللي بيكسب فيه هو التكيّف: لما الطريق يتقفل أو المستشفى تمتلي، Dijkstra بيفضل ماشي "
    "على خطته القديمة والـ ACO بيعيد التخطيط. الرقم الحقيقي للفرق هنقيسه ونكتبه، "
    "مش هنقدّره في الملف ده.",
    size=10,
)
para(
    "وحجم الخريطة من ٤٠ لـ ٦٠ عقدة مش رقم سحري: أقل من كده الخريطة تبقى مش شبه المنصورة، "
    "وأكتر من كده الـ ACO يبطأ والـ demo يتهته. الرقم ده هو نقطة التوازن، ولو حبيت "
    "نغيّره بنغيّره قبل التنفيذ مش بعده.",
    size=10,
)

# ----------------------------------------------------------------- section 11
h1("حادي عشر: خطة التنفيذ لو وافقت")
reset_numbering()
numbered("سكربت بناء الخريطة: من OSM لملف JSON، ومعاه تستات (عدد العقد، الاتصال، "
         "تثبيت المستشفيات على أقرب عقدة).")
numbered("تعديل environment والـ models عشان يقرأوا الـ JSON بدل الـ grid.")
numbered("TriageAgent + قواعد الترياج + تستات لكل نوع حالة.")
numbered("الـ API الجديد + الواجهة: فورم المريض، الضغط على الخريطة، كارت الترياج، "
         "والأولوية القابلة للتعديل.")
numbered("العوائق العشوائية بـ seed + تست إن نفس الـ seed بيرجع نفس النتيجة.")
numbered("إعادة تشغيل المقارنة ACO vs Dijkstra على الخريطة الجديدة (٥ seeds على ٣ سيناريوهات).")
numbered("تحديث PROJECT_SPEC.md و README وقسم v2 في ملف الشرح.")
numbered("صور جديدة من الواجهة (فورم المريض + كارت الترياج + الخريطة الجديدة)، "
         "وتحديث الـ zip.")

# ----------------------------------------------------------------- section 12
h1("ثاني عشر: قرارات محتاجة موافقتك قبل ما نبدأ")
table(
    ["القرار", "اللي أنا مقترحه"],
    [
        ["منطقة الخريطة", "مركز المنصورة حول مجمع المستشفيات + الدولي جنوب شرق"],
        ["حجم الخريطة", "من ٤٠ لـ ٦٠ عقدة ومن ٦٠ لـ ٩٠ طريق"],
        ["بيانات المستشفيات", "تقديرية ومجهزة للسيناريو، ومكتوبة كده صريح"],
        ["إحداثيات أحمد ماهر", "تقريبية على الشارع وثابتة على أقرب تقاطع"],
        ["TriageAgent", "وكيل رابع، rule-based، ومقدّم كـ v2 extension للتصميم اللي "
                        "الدكتور وافق عليه"],
        ["العوائق العشوائية", "شغالة by default في الديمو، وقابلة للإطفاء"],
        ["الأولوية", "تطلع من الترياج وتبقى قابلة للتعديل بإيد المشغّل"],
    ],
)
para(
    "لو أي حاجة من دول عايزها مختلفة، قولها قبل التنفيذ — بعد التنفيذ التغيير بيكلف "
    "أكتر بكتير.",
    size=10, color=RED,
)

# ----------------------------------------------------------------- section 13
h1("تلتاشر: الجملة اللي تقولها للدكتور")
para(
    "«النسخة الأولى كانت بتثبت إن الوكلاء بيتعاونوا. النسخة التانية بتثبت إن النظام "
    "بيقدر يستقبل مشكلة حقيقية بصيغة حقيقية — مكان على خريطة حقيقية، وكلام وصفي — "
    "ويحوّلها لقرار: تخصص وأولوية، وبعدها مستشفى ومسار. الإضافة الوحيدة في المعمارية "
    "وكيل رابع للترياج، وباقي النظام زي ما هو: نفس الـ FIPA، نفس الـ Contract Net، "
    "نفس الـ ACO، ونفس دالة المنفعة.»",
    size=11,
)

doc.save(OUT)
print(f"saved {OUT} {os.path.getsize(OUT)} bytes")
