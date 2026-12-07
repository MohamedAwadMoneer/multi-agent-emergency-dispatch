# -*- coding: utf-8 -*-
"""Builds the Arabic (RTL) v2 walkthrough: real screenshots, real numbers."""
import os
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "screenshots_v2")
OUT = os.path.join(HERE, "دليل_مشروع_الإسعاف_الذكي_v2.docx")

NAVY = RGBColor(0x0F, 0x2B, 0x46)
ACCENT = RGBColor(0x0B, 0x63, 0x8F)
GREY = RGBColor(0x55, 0x5F, 0x6B)

doc = Document()
sec = doc.sections[0]
sec.left_margin = Inches(0.8)
sec.right_margin = Inches(0.8)
sec.top_margin = Inches(0.7)
sec.bottom_margin = Inches(0.7)

# RTL section
sectPr = sec._sectPr
bidi = OxmlElement("w:bidi")
sectPr.append(bidi)

style = doc.styles["Normal"]
style.font.name = "Arial"
style.font.size = Pt(11)
rpr = style.element.get_or_add_rPr()
rfonts = rpr.find(qn("w:rFonts"))
if rfonts is None:
    rfonts = OxmlElement("w:rFonts")
    rpr.append(rfonts)
rfonts.set(qn("w:ascii"), "Arial")
rfonts.set(qn("w:hAnsi"), "Arial")
rfonts.set(qn("w:cs"), "Arial")
style.paragraph_format.space_after = Pt(6)
style.paragraph_format.line_spacing = 1.25


def rtl(par, align=WD_ALIGN_PARAGRAPH.RIGHT):
    pPr = par._p.get_or_add_pPr()
    b = OxmlElement("w:bidi")
    pPr.append(b)
    par.alignment = align
    for run in par.runs:
        rPr = run._element.get_or_add_rPr()
        r = OxmlElement("w:rtl")
        rPr.append(r)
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
    run.font.size = Pt(17)
    run.font.color.rgb = NAVY
    run.font.name = "Arial"
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(8)
    rtl(p)
    # bottom rule
    pPr = p._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:color"), "0B638F")
    pbdr.append(bottom)
    pPr.append(pbdr)
    if _H1_COUNT[0] > 0:
        p.paragraph_format.page_break_before = True
    _H1_COUNT[0] += 1
    return p


def h2(text):
    return para(text, size=13, bold=True, color=ACCENT, space_before=10, space_after=4)


def bullet(text, size=11):
    p = doc.add_paragraph(style="List Bullet")
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.font.name = "Arial"
    p.paragraph_format.space_after = Pt(3)
    return rtl(p)


def picture(name, caption, width=6.2):
    """Image and its caption in ONE paragraph, so they can never split across pages."""
    path = os.path.join(SHOTS, name)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_together = True
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(10)
    p.add_run().add_picture(path, width=Inches(width))
    p.add_run().add_break()
    run = p.add_run(caption)
    run.font.size = Pt(9)
    run.italic = True
    run.font.color.rgb = GREY
    run.font.name = "Arial"
    rtl(p, WD_ALIGN_PARAGRAPH.CENTER)


def table(headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    tblPr = t._tbl.tblPr
    bv = OxmlElement("w:bidiVisual")
    tblPr.append(bv)
    for i, htext in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        run = p.add_run(htext)
        run.bold = True
        run.font.size = Pt(10)
        run.font.name = "Arial"
        rtl(p, WD_ALIGN_PARAGRAPH.CENTER)
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            run = p.add_run(str(value))
            run.font.size = Pt(10)
            run.font.name = "Arial"
            rtl(p, WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    return t
# --------------------------------------------------------------------- cover
title = doc.add_paragraph()
run = title.add_run("مشروع التوجيه الديناميكي لسيارات الإسعاف والمستشفيات")
run.bold = True
run.font.size = Pt(24)
run.font.color.rgb = NAVY
run.font.name = "Arial"
title.paragraph_format.space_before = Pt(40)
rtl(title, WD_ALIGN_PARAGRAPH.CENTER)

sub = doc.add_paragraph()
run = sub.add_run("النسخة الثانية — خريطة المنصورة الحقيقية ووكيل التصنيف")
run.font.size = Pt(14)
run.font.color.rgb = ACCENT
run.font.name = "Arial"
rtl(sub, WD_ALIGN_PARAGRAPH.CENTER)

sub2 = doc.add_paragraph()
run = sub2.add_run("دليل عملي لشرح المشروع والدفاع عنه في المناقشة")
run.font.size = Pt(12)
run.font.color.rgb = GREY
run.font.name = "Arial"
sub2.paragraph_format.space_after = Pt(18)
rtl(sub2, WD_ALIGN_PARAGRAPH.CENTER)

para("الدور: System Architecture · Utility Agent · Integration",
     size=10, color=GREY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=24)

para(
    "الملف ده بالعامية المصرية المبسطة في الشرح، والمصطلحات التقنية بالإنجليزي "
    "زي ما هتقولها في المناقشة. كل صورة هنا من المشروع وهو شغّال فعلاً، وكل رقم "
    "من ملف النتائج اللي السكربت بيطلعه، مش تقدير.",
    size=11, color=GREY,
)

# ---------------------------------------------------------------- section 1
doc.add_page_break()
h1("أولاً: إيه اللي اتغير في النسخة الثانية")

para(
    "النسخة الأولى كانت خريطة مرسومة بإيدي: عشرين عقدة وأربع مستشفيات، والمشغل "
    "هو اللي كان بيكتب التخصص والأولوية بنفسه. النسخة الثانية بقت حاجة تانية "
    "خالص، وده ملخص الفرق في جدول واحد."
)
table(
    ["البند", "النسخة الأولى", "النسخة الثانية"],
    [
        ["الخريطة", "شبكة مرسومة ٢٠ عقدة", "خريطة المنصورة من OpenStreetMap: ٥٠ عقدة و٨٤ طريق"],
        ["المستشفيات", "٤ على أركان الخريطة", "٥ مستشفيات حقيقية، منهم مستشفى أطفال"],
        ["المعالم", "مفيش", "٦ معالم بأسمائها العربية"],
        ["المدخل", "تخصص وأولوية بالكتابة", "فورم مريض بالعربي ثم وكيل تصنيف"],
        ["الوكلاء", "٣", "٤ بعد إضافة TriageAgent"],
        ["العوائق", "٣ سيناريوهات ثابتة", "عوائق عشوائية بالبذرة مع حراسة أمان"],
        ["المراجعة", "سجل FIPA", "سجل FIPA زائد حدث تجاوز المشغل"],
    ],
)
para(
    "المعنى المهم: المشروع بقى بيشتغل على شبكة طرق حقيقية، وده اللي غيّر الأرقام "
    "كلها — وهنشوف ده بالتفصيل في القسم العاشر.",
    bold=True,
)

# ---------------------------------------------------------------- section 2
h1("ثانياً: الخريطة الحقيقية للمنصورة")

para(
    "الخريطة اتجابت من OpenStreetMap مرة واحدة بسكربت، واتحفظت في ملف JSON جوه "
    "المشروع، فالنظام كله بيشتغل من غير إنترنت. المنطقة هي حي الجامعة والمستشفيات "
    "في المنصورة، والحدود الجغرافية محفوظة في الملف نفسه."
)
bullet("٥٠ عقدة و٨٤ طريق، كلها متصلة ببعضها في مكوّن واحد.")
bullet("كل طريق فيه طوله الحقيقي بالمتر، ونوعه، وشكله المرسوم من OSM.")
bullet("زمن الطريق = الطول ÷ السرعة: رئيسي ٥٠، ثانوي ٤٠، فرعي ٣٠، سكني ٢٥ كم/ساعة.")
bullet("المستشفيات الخمسة: الجامعي، الطوارئ، مركز القلب والصدر، الدولي، ومستشفى الأطفال.")
bullet("نقطة الإسعاف اتثبتت على أقرب عقدة، والمسافة ٨٩ متر عن مكانها الحقيقي.")
para(
    "الترخيص مكتوب في الفوتر وفي الملفات: بيانات الخريطة من OpenStreetMap تحت "
    "ترخيص ODbL 1.0. أما عدد الأسرّة والتخصصات وأوقات الانتظار فهي بيانات مُعدّة "
    "للسيناريو الأكاديمي، مش تغذية حقيقية من المستشفيات — والجملة دي مكتوبة جوه "
    "الشاشة نفسها عشان محدش يفهمها غلط.",
    color=GREY,
)
picture("01_control_room_initial.png", "لوحة التحكم على خريطة المنصورة الحقيقية")

# ---------------------------------------------------------------- section 3
h1("ثالثاً: الوكلاء الأربعة ووظيفة كل واحد")

table(
    ["الوكيل", "نوعه", "شغله"],
    [
        ["TriageAgent", "Simple Reflex", "يحوّل كلام المشغل بالعربي لتخصص وأولوية وسبب"],
        ["AmbulanceAgent", "BDI + Contract Net", "يروح للحالة، يطلب عروض المستشفيات، يختار، وينقل"],
        ["HospitalAgent × ٥", "Contract Net", "يعرض سريره وتخصصه، ويحجز سرير لما يتم اختياره"],
        ["TrafficAgent", "Reactive", "يقفل طرق ويرفع الزحمة، ويبلّغ الإسعاف فوراً"],
    ],
)
para(
    "وفيه وكيل خامس غير برمجي هو المشغل نفسه (Operator): بيقدر يتجاوز الأولوية "
    "اللي طلعها وكيل التصنيف، والتجاوز ده بيتسجل رسالة في سجل FIPA — هنشوفها بعد "
    "شوية.",
)
para(
    "ليه أربعة وكلاء مش تلاتة؟ لأن التصنيف قرار طبي مستقل عن قرار الطريق. لو "
    "حطينا التصنيف جوه وكيل الإسعاف، الإسعاف هتبقى هي اللي بتقرر الحالة خطيرة ولا "
    "لا وهي اللي بتسوق — وده يخلي المسؤولية مش واضحة ولا قابلة للمراجعة.",
    bold=True,
)

# ---------------------------------------------------------------- section 4
h1("رابعاً: إدخال الحالة من الشاشة")

para(
    "المشغل بيبدأ من كارت Patient intake على الشمال: يختار المكان من قائمة "
    "المعالم والمستشفيات بأسمائها العربية، يكتب وصف الحالة بالعربي، ويحدد السن "
    "ويعلّم على نزيف أو فقدان وعي لو موجودين. بعد كده يضغط Run TriageAgent."
)
para(
    "فيه كمان حقل Seed واختيار Seeded obstacles: نفس البذرة بتعيد نفس التشغيل "
    "بنفس الزحمة ونفس القرارات، وده اللي بيخلي الأرقام قابلة للمراجعة.",
)

# ---------------------------------------------------------------- section 5
h1("خامساً: وكيل التصنيف وقواعده")

para(
    "الوكيل ده rule-based بالكامل: مفيش تعلّم آلي ولا موديل، وكل قرار ليه جملة "
    "سبب واحدة تتنطق في المناقشة. الخطوات بالترتيب:"
)
bullet("تطبيع النص العربي: توحيد الألف والياء والتاء المربوطة، وشيل التشكيل والتطويل وعلامات الترقيم.")
bullet("مطابقة الكلمات المفتاحية بعبارات كاملة، مع النظر من خلال السوابق الملتصقة و/ف/ب/ال — عشان «ومش بيتنفس» تتقري «مش بيتنفس».")
bullet("التخصص = صاحب أكبر عدد مطابقات. التعادل بيتحل أولاً بعدد الكلمات الحرجة، وبعدين بترتيب: قلب، رعاية مركزة، إصابات، عام.")
bullet("الأولوية: نزيف أو فقدان وعي أو عبارة حرجة تعني CRITICAL. عبارة مستعجلة تعني HIGH. غير كده MEDIUM.")

h2("التصعيد بالسن — جدول من خطوتين بالظبط")
table(
    ["من", "إلى", "الشرط"],
    [
        ["MEDIUM", "HIGH", "السن ٦٥ أو أكبر، أو ١٢ أو أصغر"],
        ["HIGH", "CRITICAL", "السن ٦٥ أو أكبر فقط"],
    ],
)
para(
    "ومفيش أي قاعدة سن تانية في الكود. السن مش بيخترع حالة حرجة من الصفر: "
    "MEDIUM متبقاش CRITICAL بسبب السن، وبتتحرك درجة واحدة بس. والصف اللي اشتغل "
    "بيظهر على الكارت نفسه وفي لوحة الوكيل."
)
picture("02_patient_form_triage.png", "حالة تنفسية: ICU و CRITICAL، والسبب مكتوب على الكارت")
picture("02b_age_escalation.png", "كدمة بسيطة لسن ٧٠: MEDIUM اتحولت HIGH، والصف اللي اشتغل ظاهر")

# ---------------------------------------------------------------- section 6
h1("سادساً: تجاوز المشغل وازاي بيتسجل")

para(
    "المشغل يقدر يغيّر الأولوية قبل الإرسال. التغيير مش بيمسح قرار الوكيل، "
    "وبيتكتب رسالة FIPA من Operator إلى Ambulance_1 فيها تلات حاجات: القيمة "
    "القديمة، القيمة الجديدة، وسبب التغيير. الرسالة دي بتظهر في سجل FIPA زي أي "
    "رسالة تانية، فلجنة المناقشة تقدر تشوف مين غيّر إيه وليه."
)
para(
    "وأول ما الرسالة توصل، وكيل الإسعاف بيعيد حساب جدول المنفعة بالأولوية "
    "الجديدة، فالجدول اللي على الشاشة بيطابق القرار النهائي.",
    bold=True,
)

# ---------------------------------------------------------------- section 7
h1("سابعاً: Contract Net ودالة المنفعة")

para(
    "وكيل الإسعاف بيبعت طلب عروض لكل المستشفيات (query)، وكل مستشفى بترد "
    "بعرض (propose) أو رفض (refuse). الرفض ليه سببين: المستشفى مليان، أو "
    "المستشفى بتاع أطفال والحالة لشخص كبير. بعد كده الإسعاف بتحسب المنفعة لكل "
    "عرض وتختار الأعلى وتبعتها agree فتحجز السرير."
)
para("المعادلة بالشكل اللي في الوثيقة:", bold=True)
para(
    "U = w1×TimeScore + w2×CapacityScore + w3×SpecialtyMatch − w4×CongestionPenalty + PediatricBonus",
    size=10, color=ACCENT,
)
table(
    ["الأولوية", "w1 الوقت", "w2 السعة", "w3 التخصص", "w4 الزحمة"],
    [
        ["CRITICAL", "0.50", "0.10", "0.35", "0.20"],
        ["HIGH", "0.40", "0.20", "0.30", "0.20"],
        ["MEDIUM", "0.30", "0.35", "0.20", "0.15"],
    ],
)
para(
    "والبونص بتاع الأطفال ٠.١٥ بيتضاف لما السن ١٤ أو أصغر والمستشفى بتاع أطفال "
    "وفيه سرير متاح. يعني الطفل بيروح مكان فيه فريق أطفال، مش أقرب مستشفى وبس.",
)
picture("05_bdi_utility.png", "جدول مقارنة المستشفيات: ETA والأسرّة والتخصص وعمود الأطفال والمنفعة")

# ---------------------------------------------------------------- section 8
h1("ثامناً: محرك ACO والانحراف الموثق")

para(
    "المعاملات زي ما اتقررت: alpha 1.0، beta 2.5، rho 0.4، Q 100، ٢٥ نملة، "
    "٣٠ تكرار. النمل بيمشي على الطرق المتاحة بس، والفرمون بيتحدث بعد كل تكرار، "
    "والطريق المسدود تكلفته لانهائية فمش بيتختار."
)
h2("نقطة الصراحة: Max-Min deviation")
para(
    "ACO العادي مفيهوش حد أدنى للفرمون، فالتكرارات الأولى ممكن تقفل مستعمرة "
    "النمل على طريق واحد. النسخة الثانية بتحفظ كل قيمة فرمون بين ٠.٠٥ و٥.٠، "
    "وبتحدد مشية النملة بعدد خطوات أقصى، والجولة مبتتحسبش إلا لو خلصت عند الهدف "
    "بالظبط. ولو مفيش ولا نملة وصلت، بيرجع لـ Dijkstra وبيعلّم النتيجة إن فيه "
    "fallback — عشان يبان في الأرقام بدل ما يتخبى."
)
picture("04_after_steps.png", "الإسعاف في الطريق: مسار ACO بالأزرق ومسار Dijkstra الوردي")

# ---------------------------------------------------------------- section 9
h1("تاسعاً: العوائق العشوائية بالبذرة")

para(
    "كل تشغيل بيسحب حدث أو حدثين بين الخطوة ٣ والخطوة ٨: قفل طريق، أو ارتفاع "
    "زحمة، أو مستشفى بيفقد أسرّته. والقرار كله من مولد عشوائي واحد مربوط بالبذرة، "
    "فنفس البذرة بتدي نفس الأحداث بنفس الترتيب."
)
para("وفيه حارسين مهمين:", bold=True)
bullet("الطريق مش بيتقفل إلا لو الإسعاف لسه عندها طريق بديل من مكانها الحالي.")
bullet("المستشفى مش بيفقد أسرّته إلا لو فيه مستشفى تانية فيها سرير.")
para(
    "ولو الطريق اللي قدام الإسعاف مالوش بديل، الحدث بيتحول لزحمة، والتنبيه اللي "
    "على الشاشة بيقول كده صريح. النظام المفروض يتحدى، مش يتزنق.",
    color=GREY,
)

# ---------------------------------------------------------------- section 10
h1("عاشراً: الأرقام الحقيقية على خريطة المنصورة")

para(
    "النتائج دي من سكربت run_benchmarks.py: خمس بذور (١١، ٢٢، ٣٣، ٤٢، ٩٩) في تلات "
    "سيناريوهات، وكل سيناريو مرتين — مرة بالسيناريو المكتوب ومرة بعوائق عشوائية. "
    "يعني تلاتين تشغيلة، مفيش رقم واحد مكتوب بإيدي."
)
table(
    ["السيناريو", "الإسعاف وصل", "Dijkstra وصل", "متوسط التوفير"],
    [
        ["قفل طريق", "٥ من ٥", "٠ من ٥", "مش قابل للمقارنة"],
        ["قفل طريق + عوائق", "٥ من ٥", "٠ من ٥", "مش قابل للمقارنة"],
        ["مستشفى امتلأ", "٥ من ٥", "٠ من ٥", "٢٣.٩٪"],
        ["مستشفى امتلأ + عوائق", "٤ من ٥", "٠ من ٥", "٦.٨٪"],
        ["زحمة الذروة", "٥ من ٥", "٥ من ٥", "١٢.٥٪"],
        ["زحمة الذروة + عوائق", "٥ من ٥", "٥ من ٥", "١٢.٥٪"],
    ],
)
para("اقرا الأرقام دي بصراحة، لأنها هي اللي هتتسأل عليها:", bold=True)
bullet("الـ ٣٤٪ بتاعة النسخة الأولى مش موجودة هنا. على شبكة طرق حقيقية فيه بدائل أقل، والمتوسط بقى ١٢.٥٪ في سيناريو الزحمة.")
bullet("في بذرة واحدة التوفير طلع صفر: الإسعاف خدت نفس الطريق اللي الستاتيك كان ماشي عليه.")
bullet("سيناريو المستشفى المليان مكسب صحّة مش مكسب وقت: Dijkstra بتوصل مستشفى مفيهاش سرير، عشان كده وصولها غير صالح ٠ من ٥.")
bullet("في تشغيلة عوائق واحدة الإسعاف كانت أبطأ من الستاتيك بنسبة ٤٥.٨٪، وفي تشغيلة تانية الاتنين اتقطع طريقهم. الرقمين مكتوبين في الملف ومش مخفيين.")
bullet("تكلفة التخطيط: ACO من ١٥ لـ ٧٥ مللي ثانية للمسار، وDijkstra من ٠.١ لـ ٠.٤ مللي ثانية. يعني التكيّف بيكلف حوالي مية ضعف في وقت الحساب — رقم صغير في مقاييس الإسعاف، بس لازم يتقال.")
picture("07_performance.png", "تبويب الأداء: مقارنة ACO و Dijkstra على نفس الطريق")

# ---------------------------------------------------------------- section 11
h1("حادي عشر: الإصلاحات الخمسة والإضافتين")

para("الخمسة دول طلبهم صاحب المشروع بعد مراجعة وثيقته، وكل واحد ليه مكان في الكود:", bold=True)
table(
    ["الإصلاح", "فين اتنفذ"],
    [
        ["١. مثال FIPA يوضح حالة HIGH رفعها السن، مش نزيف", "القسم ده وفي PROJECT_SPEC_v2"],
        ["٢. التعادل يتحل بالخطورة: ICU فوق Trauma", "core/triage.py"],
        ["٣. جدول السن من خطوتين صريح", "core/triage.py: decide_priority"],
        ["٤. مفيش وعود بأرقام النسخة الأولى", "benchmark_results.json و README"],
        ["٥. تجاوز المشغل مسجل في سجل FIPA", "core/triage.py: operator_override_message"],
    ],
)
para("والإضافتين دول مش في وثيقته، ومسجلين باسمي كإضافات:", bold=True)
bullet("مستشفى الأطفال بترفض الحالة الكبيرة (pediatric_facility_adult_case). قبل كده حالة تنفسية لسن ٧٢ كانت رايحة مستشفى الأطفال، وده غلط طبي واضح.")
bullet("قفل الطريق بيتحول لزحمة لو مفيش بديل، وده اللي بيمنع إن الإسعاف تتزنق في طريق مسدود في نص العرض.")

# ---------------------------------------------------------------- section 12
h1("ثاني عشر: الحدود وأسئلة متوقعة")

h2("الحدود اللي تقولها بنفسك")
bullet("عدد الأسرّة والتخصصات وأوقات الانتظار بيانات مُعدّة، مش تغذية حية من المستشفيات.")
bullet("الخريطة تبسيط لخمسين عقدة، فمش كل شوارع المنصورة موجودة.")
bullet("الستاتيك Dijkstra في المقارنة مجمّد بالتصميم — ده تعريف المقارنة، مش ادعاء عن إسعاف حقيقية بتعيد التخطيط.")

h2("أسئلة متوقعة وإجابات قصيرة")
qa = [
    ("ليه أربعة وكلاء؟",
     "لأن التصنيف قرار طبي مستقل عن قرار الطريق. فصله بيخلي المسؤولية واضحة وقابلة للمراجعة."),
    ("إيه اللي يمنع إن الطفل يروح مستشفى كبار؟",
     "البونص بيشد مستشفى الأطفال، ولو المستشفى بتاع أطفال فمش هتاخد حالة كبيرة أصلاً — بترفض بسبب واضح في السجل."),
    ("السن بيأثر إزاي بالظبط؟",
     "خطوتين بس: MEDIUM لـ HIGH عند ٦٥ أو ١٢، و HIGH لـ CRITICAL عند ٦٥ بس. مفيش قاعدة تانية."),
    ("ليه الرقم نزل من ٣٤٪ لـ ١٢.٥٪؟",
     "لأن الخريطة الحقيقية فيها بدائل أقل. الرقم القديم كان على شبكة مرسومة فيها بدائل كتير، والرقم الجديد هو الصح."),
    ("إيه أضعف نقطة؟",
     "على رسم ثابت ACO أغلى في وقت الحساب من Dijkstra بحوالي مية ضعف، وقيمته في التكيف مع الأحداث، مش في الأمثلية."),
    ("إزاي أثبت إن ده MAS؟",
     "أربعة وكلاء برسائل FIPA و Contract Net و conversation_id واحد، وكل قرار قابل للتتبع في السجل."),
]
for q, a in qa:
    para("س: " + q, bold=True, size=11, space_before=8, space_after=2)
    para("ج: " + a, size=11)

h1("ثالث عشر: حاجات قلها بنفسك قبل ما حد يسألك")
bullet("الصور كلها من متصفح حقيقي شغّال على المشروع، مش رسم توضيحي.")
bullet("٩٢ تست بيعدوا، والسكربت بيطلع الأرقام بنفسه.")
bullet("الأرقام من تلاتين تشغيلة، مش من تشغيلة واحدة.")
bullet("فيه انحراف واحد عن معادلات الوثيقة (Max-Min)، وسببه مكتوب في الكود — قوله الأول قبل ما حد يسأل.")
bullet("الإضافتين بتوعي (رفض مستشفى الأطفال، وتحويل القفل لزحمة) مذكورين باسمي، ومش منسوبين لوثيقة حد تاني.")

para(
    "آخر نصيحة: متقراش الملف ده في المناقشة. افتح المشروع، اضغط Run TriageAgent، "
    "وبعدها Step، وقفل طريق بإيدك. اللي هيشوفه بعينه أقوى من أي كلام.",
    bold=True, space_before=14,
)

doc.save(OUT)
print("saved", OUT, os.path.getsize(OUT), "bytes")
