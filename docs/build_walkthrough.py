# -*- coding: utf-8 -*-
"""Builds the Arabic (RTL) walkthrough document with the real screenshots."""
import os
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "screenshots")
OUT = os.path.join(HERE, "دليل_مشروع_الإسعاف_الذكي.docx")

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
run = sub.add_run("نظام متعدد الوكلاء — Agent-Based Systems")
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
    "هذا الملف مكتوب بالعامية المصرية المبسطة في الشرح، مع المصطلحات التقنية "
    "بالإنجليزية كما ستقولها في المناقشة. كل صورة هنا مأخوذة من المشروع وهو "
    "شغّال فعلاً، مش رسم توضيحي.",
    size=11, color=GREY,
)

# ---------------------------------------------------------------- section 1
doc.add_page_break()
h1("أولاً: المشروع في دقيقة واحدة")
para(
    "الفكرة: بلاغ طوارئ بيوصل، وفيه إسعاف واحدة في المدينة. الإسعاف لازم تروح "
    "لمكان البلاغ، وفي نفس الوقت تختار المستشفى المناسب، وتوصل بأسرع وقت. "
    "المشكلة إن الطرق بتتغير: طريق بيتقفل، وزحمة بتزيد. الحل التقليدي إنك تحسب "
    "أقصر طريق مرة واحدة — وده اللي بيمثله الـ Static Dijkstra. الحل بتاعنا إن "
    "فيه نظام متعدد الوكلاء بيفكر ويعيد التخطيط لحظة بلحظة."
)
para(
    "الجملة اللي تقولها في أول العرض: «إحنا بنقارن وكيل ذكي بيعيد التخطيط مع حل "
    "ستاتيك بيحسب المسار مرة واحدة، على نفس الأحداث ونفس الخريطة، والأرقام هي "
    "اللي بتحكم.»",
    bold=True,
)

h2("الثلاث وكلاء (Agents) ووظيفة كل واحد")
bullet("TrafficAgent: بيملك شبكة الطرق. هو الوحيد اللي بيقفل طريق أو يزوّد زحمة. "
       "أول ما يعمل تغيير، يبعت رسالة FIPA ACL من نوع inform للإسعاف.")
bullet("HospitalAgent: كل مستشفى وكيل مستقل. عنده عدد أسرّة، وتخصصات، ووقت انتظار. "
       "لما الإسعاف تسأل، بيرد بـ propose لو عنده سرير، أو refuse لو ممتلئ.")
bullet("AmbulanceAgent: العقل. معمارية Hybrid BDI + Utility. عنده معتقدات "
       "(Beliefs) ورغبات (Desires) ونوايا (Intentions)، وفيه طبقة تفاعلية سريعة "
       "(Reactive) بتوقف الحركة وتعيد التخطيط فوراً لما طريق يتقفل.")

h2("ليه ده Multi-Agent System مش مجرد خوارزمية؟")
para(
    "ده أهم سؤال ممكن يتسأل. الإجابة: الـ ACO لوحده خوارزمية تحسين (Optimization) "
    "وبتحقق تنسيق غير مباشر اسمه Stigmergy عن طريق الفيرومونات — لكنها مش نظام "
    "متعدد الوكلاء. النظام بيبقى MAS لما يكون فيه كيانات مستقلة، لكل واحد حالة "
    "وأهداف خاصة، وبيتواصلوا برسائل. عندنا تلات أنواع وكلاء، بيتكلموا FIPA ACL، "
    "وبيتنسقوا بـ Contract Net Protocol. الـ ACO مجرد محرك جوه وكيل الإسعاف."
)

# ---------------------------------------------------------------- section 2
pass  # section start handled by page_break_before on h1
h1("ثانياً: الصورة العامة — لوحة التحكم الحقيقية")
para(
    "دي الشاشة اللي هتفتحها في العرض. تلات أعمدة: على الشمال لوحة التحكم، في "
    "النص الخريطة، على اليمين عقل الوكلاء (BDI والرسائل والأداء)."
)
picture("01_control_room_initial.png",
        "الصورة ١: لوحة التحكم بعد فتح المشروع. الخريطة ٢٠ عقدة و٤ مستشفيات، "
        "والمسار الأزرق هو مسار الـ ACO الحالي، والمتقطع الوردي هو مسار Dijkstra الثابت.")

para(
    "اللي بتشرحه وأنت واقف هنا: العقد (N0 لحد N19) بإحداثيات ثابتة، والمستشفيات "
    "الأربعة على الأطراف بأعداد الأسرّة (3/5، 2/4، 4/6، 4/5). اللون بيدل على "
    "حالة الطريق: أخضر فاتح سالك، أصفر متوسط، برتقالي مزدحم، وأحمر متقطع مقفول."
)

h2("الخريطة بتتقري إزاي؟")
bullet("كل خط بين عقدتين = طريق، وله base_time و traffic_level و pheromone.")
bullet("المثلث الأزرق/الدائرة الزرقاء = الإسعاف، وبيتحرك عقدة كل خطوة (step).")
bullet("النجمة الحمراء = مكان البلاغ.")
bullet("لو ضغطت على أي طريق، بيتقفل فوراً، والـ TrafficAgent يبعت inform، والإسعاف تعيد التخطيط. جرّبها في العرض — دي أقوى لحظة.")

# ---------------------------------------------------------------- section 3
pass  # section start handled by page_break_before on h1
h1("ثالثاً: الـ Backend — شرح كل ملف")
para(
    "الهيكل زي ما الوثيقة طلبت بالظبط: مجلد backend فيه core و tests، وكل ملف "
    "مسؤول عن طبقة واحدة. الترتيب ده هو اللي هتمشي عليه في الشرح."
)
table(
    ["الملف", "مسؤول عن إيه", "الجملة اللي تقولها"],
    [
        ["models.py", "كل الـ Schemas والثوابت", "ده العقد بين كل الأجزاء: أنواع الرسائل، والأولويات، والتخصصات، وشكل رسالة FIPA."],
        ["environment.py", "المدينة: ٢٠ عقدة و٣٤ طريق و٤ مستشفيات", "كل طريق فيه base_time و traffic_level و is_closed و pheromone، والتكلفة = base × traffic."],
        ["fipa_acl.py", "الرسائل وسجلها", "كل رسالة بتتسجل بـ timestamp و step و conversation_id، فتقدر تتابع الحوار كامل."],
        ["aco.py", "محرك البحث عن المسار", "٢٥ نملة، ٣٠ تكرار، والفيرومون بيتبخر عشان النظام يتكيف."],
        ["baseline.py", "Dijkstra الثابت", "بيحسب المسار مرة واحدة في الخطوة صفر ومش بيرجع يخطط تاني."],
        ["agents.py", "الوكلاء التلاتة", "هنا الـ BDI والـ Utility والـ Contract Net والطبقة التفاعلية."],
        ["simulation.py", "حلقة المحاكاة والسيناريوهات", "كل step: الأحداث المجدولة، الإسعاف تتحرك عقدة، والـ baseline كمان."],
        ["main.py", "FastAPI", "ستة endpoints بتشغّل المحاكاة وتغيّر الطرق والأسرّة لايف."],
    ],
)

h2("environment.py — البيئة")
para(
    "المدينة شبكة ٥×٤ = ٢٠ عقدة، و٣١ طريق أفقي ورأسي + ٣ طرق قطرية = ٣٤ طريق. "
    "التكلفة الفعلية للطريق: لو مقفول تبقى لا نهائية، وإلا base_time × traffic_level. "
    "ده معناه إن قفل طريق بيغيّر الرسم البياني نفسه، مش بس الوزن."
)

h2("fipa_acl.py — الرسائل")
para(
    "اخترنا FIPA ACL مش KQML لأن FIPA بيفرض حقل ontology (يوحّد معنى المصطلحات) "
    "وحقل conversation_id (يربط كل خطوات الحوار في جولة واحدة). الرسالة بتتحقق "
    "بـ Pydantic، فأي performative غلط أو ontology غلط بترفض."
)

# ---------------------------------------------------------------- section 4
pass  # section start handled by page_break_before on h1
h1("رابعاً: محرك ACO — بالمعاملات الحقيقية")
para(
    "المعادلات اللي في الوثيقة منفذة حرفياً: احتمال الانتقال، والتبخر، والترسيب."
)
table(
    ["المعامل", "القيمة", "معناه في جملة"],
    [
        ["alpha", "1.0", "وزن الفيرومون — قد إيه النملة تثق في أثر اللي سبقوها"],
        ["beta", "2.5", "وزن المسافة — قد إيه تفضل الطريق القصير"],
        ["rho", "0.4", "نسبة التبخر — عالية عشان النظام ينسى القديم بسرعة ويتكيف"],
        ["Q", "100", "مقدار الفيرومون اللي بيتحط على المسار"],
        ["num_ants", "25", "عدد النمل في كل تكرار"],
        ["iterations", "30", "عدد التكرارات"],
    ],
)

h2("نقطة الصراحة المهمة: Max-Min deviation")
para(
    "دي أهم نقطة تقنية، ولازم تقولها بنفسك قبل ما حد يسألك. لما نفذنا المعادلات "
    "زي ما هي بـ Q=100، طلع إن الـ Ant System العادي بيقفل على أول مسار لقاه: "
    "النمل كله بيقلد نفسه، والنتيجة كانت أسوأ من الأمثل بحوالي ٦٢٪ في المتوسط. "
    "السبب إن تكاليف الطرق في المدينة متقاربة، فـ eta = 1/cost مش بيدي إشارة اتجاه."
)
para(
    "الحل: سيبت كل المعاملات زي ما هي (alpha و beta و rho و Q وعدد النمل والتكرارات)، "
    "وضفت حدين للفيرومون (Max-Min) وخلّيت الترسيب للمسار الأفضل بس. الفرق نزل من "
    "٦٢٪ لـ ٠.١٢٪ في المتوسط. الشرح في الكود مكتوب في aco.py وفي PROJECT_SPEC.md "
    "القسم ٥، وده يخليك في موقف قوي لو الدكتور سأل: إنت مطبّق المواصفة، ومصلّح "
    "نقطة ضعف معروفة في الخوارزمية، ومثبت بالأرقام."
)

h2("الفيرومون كـ Stigmergy")
para(
    "الفيرومون مش جوه النملة، هو مكتوب على الطريق نفسه في البيئة. ده معناه إن "
    "الإسعاف لو أعادت التخطيط، بتستفيد من أثر الجولات السابقة. ولما طريق يتقفل، "
    "بيمسح ٨٥٪ من فيرومونه عشان النمل ما يفضلش يمشي عليه."
)
picture("09_pheromone_heatmap.png",
        "الصورة ٢: Pheromone heatmap شغالة. سُمك الخط وشفافيته بيعكسوا قوة الأثر على كل طريق "
        "(القيم متطبَّعة من ٠ لـ ١). لاحظ إن الطرق اللي استخدمها المسار أسمك.")

# ---------------------------------------------------------------- section 5
pass  # section start handled by page_break_before on h1
h1("خامساً: دالة المنفعة (Utility) — ده الجزء بتاعك")
para(
    "الفكرة اللي لازم توصّلها: الإسعاف مش بتختار أقرب مستشفى. بتقيّم كل مستشفى "
    "بدرجة رقمية بتجمع أربع حاجات، والأوزان بتتغير حسب خطورة الحالة."
)
para(
    "U = w1 × (1 / (1 + eta/10)) + w2 × (beds / max_beds) + w3 × specialty_match − w4 × congestion_penalty",
    bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, size=11,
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
    "اقرا الجدول ده كسياسة: في الحالة الحرجة الوقت والتخصص أهم حاجة، والسعة شبه "
    "مالهاش وزن — لأن المريض اللي بيموت مش هيفرق معاه لو المستشفى مليان شوية. "
    "في الحالة المتوسطة العكس: السعة بتاخد أعلى وزن، لأن الحالة مستقرة وتقدر تستنى."
)
para(
    "وspecialty_match = 1.0 لو المستشفى عنده التخصص المطلوب، و 0.25 لو مش عنده — "
    "مش صفر، عشان لو مفيش أي مستشفى فيه التخصص، النظام يختار الأقل سوءاً بدل ما "
    "يفشل تماماً. دي قرار تصميم تقوله بثقة."
)
picture("04_bdi_utility_tab.png",
        "الصورة ٣: تبويب BDI & Utility. فوق المعتقدات والرغبات والنوايا، وتحت جدول "
        "مقارنة المستشفيات بالـ ETA والأسرّة والتخصص ودرجة المنفعة. H3 كسب بـ 0.701.")

h2("ليه Utility مش Goal-Based؟")
para(
    "الـ Goal-Based بيقول «روح لأي مستشفى» وخلاص، فكل المستشفيات متساوية عنده. "
    "الـ Utility بيوازن بين أهداف متعارضة: أسرع، وأقرب سرير، والتخصص الصح. الجدول "
    "اللي فوق هو الفرق — نفس الحالة، أوزان مختلفة، قرار مختلف."
)

# ---------------------------------------------------------------- section 6
pass  # section start handled by page_break_before on h1
h1("سادساً: FIPA ACL و Contract Net — الحوار")
para("تسلسل الرسائل في أي بلاغ، وده اللي بتشوفه في تبويب الـ FIPA Log:")
table(
    ["#", "Performative", "من → إلى", "المحتوى"],
    [
        ["١", "query", "Ambulance_1 → ALL_HOSPITALS", "طلب عروض: مكان البلاغ، التخصص، الأولوية"],
        ["٢", "propose", "Hospital_Hx → Ambulance_1", "عدد الأسرّة، تطابق التخصص، وقت الانتظار"],
        ["٣", "refuse", "Hospital_Hx → Ambulance_1", "capacity_full — مفيش أسرّة"],
        ["٤", "agree", "Ambulance_1 → Hospital_Hx", "reserve_bed مع eta_min و utility_score"],
        ["٥", "inform", "TrafficAgent → Ambulance_1", "road_closed أو traffic_update"],
        ["٦", "inform", "Hospital_Hx → Ambulance_1", "capacity_full أثناء الطريق"],
    ],
)
picture("05_fipa_acl_log.png",
        "الصورة ٤: سجل FIPA ACL الحقيقي. الألوان حسب نوع الرسالة، والرسالة المفتوحة "
        "بتوضح الـ JSON كامل: TrafficAgent بعت inform إن الطريق N7-N16 اتقفل بسبب حادث.")
para(
    "الإسعاف هي الـ Manager في الـ Contract Net، والمستشفيات هي الـ Contractors. "
    "لما مستشفى يرفض، الإسعاف مش بتقف — بتقيّم العروض اللي وصلتها وبتاخد الأفضل. "
    "ولو مفيش أي عرض، بتسجل alert إن مفيش مستشفى قادر يستقبل."
)

h2("الطبقة التفاعلية (Reactive Layer) — الفرق بين BDI عادي وHybrid")
para(
    "الـ BDI لوحده بيفكر في دورته. الطبقة التفاعلية بتخلي الوكيل يتصرف فوراً: أول ما "
    "رسالة inform توصل إن الطريق اللي هو ماشي فيه اتقفل، بيوقف، يحدّث معتقداته، "
    "ويشغّل ACO من جديد في نفس اللحظة. ده اللي بيخليه Hybrid."
)

# ---------------------------------------------------------------- section 7
pass  # section start handled by page_break_before on h1
h1("سابعاً: السيناريوهات الثلاثة — والصور من التشغيل")
h2("السيناريو ١: قفل طريق مفاجئ")
para(
    "البلاغ في N12 تخصص Trauma وأولوية CRITICAL. عند الخطوة ٢، الطريق اللي على "
    "مسار الإسعاف بيتقفل. اللي يحصل: inform → إعادة تخطيط بـ ACO → مسار بديل."
)
picture("03_scenario1_reroute.png",
        "الصورة ٥: بعد إعادة التخطيط. الشريط البرتقالي فوق بيقول Road N7-N16 closed, re-routed with ACO. "
        "الطريق المقفول أحمر متقطع، والمسار الأزرق لفّ حواليه، والمعتقدات اتحدثت: known road changes = 1.")
para(
    "الرقم اللي تقوله: في ٥ تشغيلات، الإسعاف وصلت ٥/٥، والـ Dijkstra الثابت "
    "ماوصلش ولا مرة لأنه كان ماشي في نفس الطريق المقفول ووقف."
)

h2("السيناريو ٢: المستشفى امتلأ في نص الطريق")
para(
    "البلاغ في N3 تخصص Cardio. الإسعاف اختارت H2 (أقرب مستشفى قلب). في الخطوة ٢، "
    "H2 أسرّتها بقت صفر. الـ HospitalAgent بيبعت inform capacity_full، والإسعاف "
    "بتعيد جولة Contract Net كاملة وبتختار H4."
)
picture("07_scenario2_hospital_full.png",
        "الصورة ٦: بعد إعادة التفاوض. المستشفى اتغيرت، والجدول بيوضح درجات المنفعة للمستشفيات بعد التحديث.")
para(
    "خد بالك من الرقم ده وفسّره بنفسك: الـ Dijkstra وصل أسرع بحوالي ٥ دقايق، لكنه "
    "وصل لمستشفى مفيهاش سرير في ٥/٥ حالات. فهو «أسرع» على الورق، لكن نتيجته غير "
    "صالحة طبياً. ده مكسب صحّة مش مكسب وقت — ولو سألوك، ده الجواب."
)

h2("السيناريو ٣: زحمة ساعة الذروة")
para(
    "البلاغ في N8 تخصص ICU. عند الخطوة ١، الطرق الوسطانية بقت ٣.٥ ضعف. الـ ACO "
    "لفّت حول الزحمة، والـ Dijkstra قعد على مساره."
)
picture("08_scenario3_rush_hour.png",
        "الصورة ٧: الزحمة ظاهرة بالبرتقالي على الطرق الوسطانية، والمسار الأزرق بيلف حولها.")
picture("10_metrics_rush_hour.png",
        "الصورة ٨: تبويب الأداء بعد وصول الإسعاف. ACO = ٧.٨٢ دقيقة، Dijkstra = ١٤.٥٨ دقيقة، "
        "توفير ٤٦.٣٪. الأرقام دي من التشغيل الفعلي، مش تقديرية.")
para(
    "في المتوسط على ٥ تشغيلات: ACO ٧.٧٢ دقيقة مقابل ١٢.٥٠ للـ Dijkstra، يعني توفير "
    "٣٤.٣٪. وفي seed واحد بس (٤٤) التوفير طلع ٠٪ لأن المسارين طلعوا نفس المسار — "
    "وسيبتها في النتايج زي ما هي، لأن ده الأمانة العلمية."
)

# ---------------------------------------------------------------- section 8
pass  # section start handled by page_break_before on h1
h1("ثامناً: الـ REST API والـ Frontend")
para("ستة endpoints، وكلها موجودة في main.py ومختبرة:")
table(
    ["Endpoint", "وظيفته"],
    [
        ["POST /api/sim/init", "يبدأ محاكاة جديدة ببلاغ محدد"],
        ["POST /api/sim/step", "يتقدم خطوة واحدة: الإسعاف تتحرك عقدة"],
        ["POST /api/sim/event/road", "يقفل/يفتح طريق أو يغير الزحمة لايف"],
        ["POST /api/sim/event/hospital", "يغير عدد الأسرّة لايف"],
        ["POST /api/sim/scenario/{id}", "يشغّل سيناريو جاهز"],
        ["GET /api/sim/state", "يرجّع snapshot كامل للواجهة"],
    ],
)
para(
    "الـ Frontend خمس كومبوننت: CityMap (الخريطة SVG)، ControlPanel (الأزرار "
    "والسيناريوهات)، BDIInspector (المعتقدات وجدول المنفعة)، FipaLog (سجل الرسائل "
    "بالألوان)، MetricsChart (مقارنة الأعمدة بـ Recharts). وApp.jsx بيربطهم في "
    "تخطيط تلات أعمدة."
)

# ---------------------------------------------------------------- section 9
pass  # section start handled by page_break_before on h1
h1("تاسعاً: دورك أنت — System Architecture و Utility و Integration")
para(
    "ده الجزء اللي بيتكلم فيه عن شغلك بالتحديد. قوله بصيغة قرارات، مش مهام."
)
h2("١. قرار المعمارية: ليه ٣ وكلاء بالظبط؟")
para(
    "لأن كل وحدة تغيير مستقلة. الطرق بتتغير من مصدر، والأسرّة بتتغير من مصدر تاني، "
    "والقرار في مكان تالت. لو حطيت كل ده في كلاس واحد، أي تغيير في سياسة المستشفى "
    "هيلمس كود التوجيه. الفصل خلّى كل ملف يقدر يتغير لوحده، وده اللي سمح نختبر كل "
    "طبقة منفصلة."
)
h2("٢. قرار دالة المنفعة: ليه أوزان متغيرة؟")
para(
    "لأن «الأفضل» مش ثابت. في حالة حرجة، الثانية بتفرق أكتر من سرير فاضي. في حالة "
    "مستقرة، الضغط على المستشفى هو اللي يفرق. لو استخدمت أوزان ثابتة، كنت هتاخد "
    "قرار غلط في نص الحالات. الجدول ده هو السياسة، والكود بيقرا منه."
)
h2("٣. قرار التكامل: ليه Pydantic على كل رسالة؟")
para(
    "لأن أي غلط في اسم حقل بين الوكلاء بيظهر كخطأ صامت. التحقق في الحدود خلّى "
    "الاختبارات تكشف المشكلة فوراً، وخلّى الواجهة تعتمد على نفس الشكل. وده كمان "
    "اللي خلّى الـ ٢٤ تست يعدّوا من غير ما أضيع وقت في تتبع أخطاء غامضة."
)
h2("٤. قرار الحدود: ليه MAX_STEPS = 200؟")
para(
    "عشان أضمن إن مفيش محاكاة تلف للأبد لو حصل مسار ميت أو مستشفى كله رفض. أي نظام "
    "فيه إعادة تخطيط لازم يكون فيه حد أقصى واضح."
)

# ---------------------------------------------------------------- section 10
pass  # section start handled by page_break_before on h1
h1("عاشراً: أسئلة متوقعة وإجابات قصيرة")
qa = [
    ("ليه ACO مش PSO؟",
     "PSO مصممة لفضاء متصل، والمدينة شبكة منفصلة من عقد وطرق. ACO بتبني المسار خطوة "
     "بخطوة على الشبكة، فطبيعتها تناسب المشكلة."),
    ("هل ACO لوحدها MAS؟",
     "لا. ACO تحسين سربي وتنسيق غير مباشر. الـ MAS عندنا هو التلات وكلاء برسائل FIPA "
     "وContract Net، والـ ACO محرك جوه وكيل الإسعاف."),
    ("إيه اللي BDI ضافته فوق Utility؟",
     "فصل واضح بين المعرفة (Beliefs) والأهداف (Desires) والالتزام (Intentions)، "
     "والطبقة التفاعلية اللي بتتصرف فوراً بدل ما تستنى الدورة الجاية."),
    ("ليه FIPA ACL مش KQML؟",
     "لأن FIPA بيفرض ontology و conversation_id، فالرسائل ليها معنى موحد وحوار متعدد "
     "الخطوات قابل للتتبع."),
    ("إثبات إن النظام أحسن من الحل التقليدي؟",
     "مقارنة مباشرة على نفس الأحداث: قفل طريق — الوكيل وصل ٥/٥ والستاتيك ٠/٥. زحمة — "
     "توفير ٣٤٪ في المتوسط. مستشفى امتلأ — الوكيل بدّل، والستاتيك وصل لمستشفى مفيهاش سرير."),
    ("إيه أضعف نقطة في المشروع؟",
     "على خريطة ثابتة الـ ACO مش أسرع من Dijkstra: التكلفة أعلى بحوالي ٠.١٢٪ والوقت "
     "الحسابي أكبر بكتير. قيمته في التكيف، مش في الأمثلية على رسم ثابت."),
]
for q, a in qa:
    para("س: " + q, bold=True, size=11, space_before=8, space_after=2)
    para("ج: " + a, size=11)

h1("حادي عشر: حاجات قلها بنفسك قبل ما حد يسألك")
bullet("الـ Frontend اتبنى وبيترجم، والصور هنا من متصفح حقيقي شغّال على المشروع.")
bullet("الـ ٢٤ تست بيعدوا، وأعدت تشغيلهم من نسخة فاضية من الـ zip.")
bullet("أرقام المقارنة من ٥ تشغيلات لكل سيناريو، مش من تشغيلة واحدة.")
bullet("في انحراف واحد عن معادلات الوثيقة (Max-Min)، وسببه مكتوب في الكود — قوله الأول.")

para(
    "آخر نصيحة: متقراش الملف ده في المناقشة. افتح المشروع، اضغط Step، وقفل طريق "
    "بإيدك. اللي هيشوفه بعينه أقوى من أي كلام.",
    bold=True, space_before=14,
)

doc.save(OUT)
print("saved", OUT, os.path.getsize(OUT), "bytes")
