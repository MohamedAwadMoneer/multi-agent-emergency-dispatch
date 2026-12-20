"""TriageAgent: Arabic rules, negation, clinical synonyms, fail-safe & 55-case benchmark."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pytest

from core.models import PatientInput, Priority, Specialty
from core.triage import (
    CRITICAL_KEYWORDS,
    HIGH_KEYWORDS,
    ROUTINE_KEYWORDS,
    SPECIALTY_KEYWORDS,
    normalize_arabic,
    triage_patient,
)


def triage(text: str, age: int = 30, bleeding: bool = False,
           unconscious: bool = False):
    return triage_patient(PatientInput(node_id="N22", case_text=text, age=age,
                                       bleeding=bleeding, unconscious=unconscious))


# --------------------------------------------------------------------------
# Existing core tests (preserved)
# --------------------------------------------------------------------------
def test_normalisation_unifies_alef_ya_and_ta_marbuta():
    assert normalize_arabic("إسعاف") == normalize_arabic("اسعاف")
    assert normalize_arabic("مستشفى") == normalize_arabic("مستشفي")
    assert "ال" not in normalize_arabic("الحادث").split()


def test_breathing_case_goes_to_icu_not_trauma():
    result = triage("حادث ومش بيتنفس")
    assert result.specialty == Specialty.ICU
    assert result.priority == Priority.CRITICAL


def test_chest_pain_is_cardio():
    result = triage("ألم شديد في الصدر")
    assert result.specialty == Specialty.CARDIO
    assert result.priority == Priority.HIGH


def test_bleeding_alone_is_critical():
    result = triage("جرح بسيط", bleeding=True)
    assert result.priority == Priority.CRITICAL


def test_age_escalates_medium_to_high_for_child_and_elderly():
    child = triage("كدمة بسيطة", age=8)
    elderly = triage("كدمة بسيطة", age=70)
    adult = triage("كدمة بسيطة", age=40)
    assert child.priority == Priority.HIGH
    assert elderly.priority == Priority.HIGH
    assert adult.priority == Priority.MEDIUM
    assert "MEDIUM -> HIGH" in child.age_effect
    assert adult.age_effect == ""


def test_age_escalates_high_to_critical_for_the_elderly_only():
    elderly = triage("ألم شديد في الصدر", age=72)
    child = triage("ألم شديد في الصدر", age=9)
    assert elderly.priority == Priority.CRITICAL
    assert child.priority == Priority.HIGH
    assert "HIGH -> CRITICAL" in elderly.age_effect


def test_age_never_invents_a_critical_case_out_of_nothing():
    assert triage("كدمة بسيطة", age=95).priority != Priority.CRITICAL


def test_rationale_names_the_matched_keywords():
    result = triage("مش بيتنفس")
    assert "مش بيتنفس" in result.rationale
    assert result.matched_keywords


# --------------------------------------------------------------------------
# Keyword table hygiene
# --------------------------------------------------------------------------
def test_all_keyword_tables_are_pre_normalized():
    all_keywords = (
        list(CRITICAL_KEYWORDS)
        + list(HIGH_KEYWORDS)
        + list(ROUTINE_KEYWORDS)
        + [kw for kws in SPECIALTY_KEYWORDS.values() for kw in kws]
    )
    for kw in all_keywords:
        assert normalize_arabic(kw) == kw, f"Keyword {kw!r} is not normalized"


# --------------------------------------------------------------------------
# 1. Negation handling (Arabic & Egyptian dialect)
# --------------------------------------------------------------------------
def test_negation_blocks_false_positive_bleeding_and_coma():
    result = triage("مفيش نزيف ولا غيبوبة")
    assert result.priority != Priority.CRITICAL
    assert "نزيف" not in result.matched_keywords
    assert "غيبوبه" not in result.matched_keywords
    assert "نزيف" in result.negated_keywords
    assert "غيبوبه" in result.negated_keywords
    assert result.needs_operator_review is True


def test_negation_blocks_false_positive_hypertension():
    result = triage("مش عنده ضغط")
    assert result.priority != Priority.HIGH
    assert result.specialty == Specialty.GENERAL
    assert "ضغط" in result.negated_keywords


def test_negation_with_various_arabic_negators():
    cases = [
        "ما فيش ألم في الصدر، مجرد صداع بسيط",
        "لا يوجد كسر أو نزيف، كدمة بسيطة",
        "بدون إغماء وبلا تشنجات، برد ورشح",
        "لم يغمى عليه، كدمة بسيطة",
        "غير مصاب بنزيف، خدش بسيط",
    ]
    for text in cases:
        res = triage(text, age=30)
        assert res.priority == Priority.MEDIUM, f"Failed for {text!r}: {res}"
        assert res.needs_operator_review is False


def test_negation_respects_contrast_and_clause_boundaries():
    r1 = triage("مفيش نزيف بس عنده كسر في الرجل")
    assert r1.specialty == Specialty.TRAUMA
    assert r1.priority == Priority.HIGH
    assert "كسر" in r1.matched_keywords
    assert "نزيف" in r1.negated_keywords

    r2 = triage("مفيش غيبوبة، عنده وجع في الصدر")
    assert r2.specialty == Specialty.CARDIO
    assert r2.priority == Priority.HIGH
    assert "غيبوبه" in r2.negated_keywords


def test_affirmed_occurrence_overrides_earlier_negation():
    result = triage("مفيش نزيف خارجي بس في نزيف داخلي")
    assert result.specialty == Specialty.TRAUMA
    assert result.priority == Priority.CRITICAL


def test_self_negated_red_flags_are_not_suppressed():
    for text, expected_spec in [
        ("مش بيتنفس", Specialty.ICU),
        ("مش واعي", Specialty.ICU),
        ("غير واعي", Specialty.ICU),
        ("مش قادر ياخد نفسه", Specialty.ICU),
        ("مش حاسس بدراعي الشمال", Specialty.CARDIO),
        ("مفيش نبض", Specialty.CARDIO),
    ]:
        res = triage(text)
        assert res.priority == Priority.CRITICAL, f"Under-triaged {text!r}: {res}"
        assert res.specialty == expected_spec, f"Wrong specialty for {text!r}: {res}"


# --------------------------------------------------------------------------
# 2. Expanded Egyptian Arabic & clinical synonyms
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text,age,expected_specialty,expected_priority",
    [
        # Unconsciousness
        ("مش واعي خالص", 35, Specialty.ICU, Priority.CRITICAL),
        ("فاقد الوعي في الشارع", 40, Specialty.ICU, Priority.CRITICAL),
        ("أغمى عليه فجأة", 28, Specialty.ICU, Priority.CRITICAL),
        # Pregnancy bleeding
        ("ست حامل بتنزف جامد", 27, Specialty.TRAUMA, Priority.CRITICAL),
        ("نزيف حمل في الشهر السابع", 30, Specialty.TRAUMA, Priority.CRITICAL),
        # Choking / airway
        ("طفل بيتخنق ومش قادر ياخد نفسه", 5, Specialty.ICU, Priority.CRITICAL),
        ("بيتخنق من الأكل", 45, Specialty.ICU, Priority.CRITICAL),
        ("مش قادر ياخد نفسه خالص", 50, Specialty.ICU, Priority.CRITICAL),
        # Stroke / cardiac red flags
        ("مش حاسس بدراعي الشمال", 55, Specialty.CARDIO, Priority.CRITICAL),
        ("وجع في الصدر وعرق بارد", 52, Specialty.CARDIO, Priority.CRITICAL),
        ("عرق بارد مع دوخة", 48, Specialty.CARDIO, Priority.CRITICAL),
        ("تنميل في الدراع الشمال", 60, Specialty.CARDIO, Priority.CRITICAL),
        ("تنميل في الإيد", 35, Specialty.CARDIO, Priority.HIGH),
        ("وجع في الصدر", 42, Specialty.CARDIO, Priority.HIGH),
        # Pediatric seizures
        ("الطفل بيتشنّج وعنده سخونية", 4, Specialty.ICU, Priority.CRITICAL),
        ("تشنجات متكررة عند طفل", 6, Specialty.ICU, Priority.CRITICAL),
    ],
)
def test_egyptian_arabic_clinical_synonyms(text, age, expected_specialty, expected_priority):
    res = triage(text, age=age)
    assert res.specialty == expected_specialty, f"{text!r} -> {res}"
    assert res.priority == expected_priority, f"{text!r} -> {res}"


# --------------------------------------------------------------------------
# 3. Fail-safe policy (never silently downgrade)
# --------------------------------------------------------------------------
@pytest.mark.parametrize("empty_text", ["", "   ", "\t\n  "])
def test_empty_or_whitespace_input_triggers_fail_safe_review(empty_text):
    res = triage(empty_text, age=30)
    assert res.needs_operator_review is True
    assert res.review_reason == "empty_input"
    assert res.priority != Priority.MEDIUM
    assert res.priority == Priority.HIGH


def test_empty_input_with_critical_flag_stays_critical_and_flags_review():
    res = triage("   ", age=30, bleeding=True)
    assert res.priority == Priority.CRITICAL
    assert res.needs_operator_review is True


@pytest.mark.parametrize(
    "ambiguous_text",
    [
        "مش كويس خالص",
        "الحقوني بسرعة في حاجة غلط",
        "مريض في الشارع",
        "حالة غريبة ومش عارفين إيه السبب",
        "???",
    ],
)
def test_unrecognized_or_ambiguous_text_never_silently_defaults_to_medium(ambiguous_text):
    res = triage(ambiguous_text, age=35)
    assert res.needs_operator_review is True
    assert res.review_reason == "unrecognized_symptoms"
    assert res.priority == Priority.HIGH


# --------------------------------------------------------------------------
# 4. Development Set (55 cases) & Held-Out Evaluation Set (24 fresh cases)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class BenchmarkCase:
    id: str
    category: str
    text: str
    age: int = 30
    bleeding: bool = False
    unconscious: bool = False
    expected_priority: Priority = Priority.MEDIUM
    expected_specialty: Optional[Specialty] = None
    expected_review: Optional[bool] = None


DEV_BENCHMARK_CASES = [
    # --- Critical emergencies (20 cases) ---
    BenchmarkCase("C01", "critical", "مريض مش بيتنفس خالص", 45, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("C02", "critical", "فاقد الوعي ومش بيرد علينا", 50, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("C03", "critical", "أغمى عليه في الشارع فجأة", 38, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("C04", "critical", "مش واعي نهائي", 29, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("C05", "critical", "ست حامل بتنزف جامد", 26, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("C06", "critical", "نزيف حمل شديد في البيت", 31, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("C07", "critical", "طفل بيتخنق بعد ما بلع حاجة", 4, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("C08", "critical", "مش قادر ياخد نفسه ووشه أزرق", 55, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("C09", "critical", "مش حاسس بدراعي الشمال", 58, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("C10", "critical", "وجع في الصدر وعرق بارد", 52, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("C11", "critical", "تنميل في الدراع الشمال ولسانه تقيل", 61, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("C12", "critical", "اشتباه جلطة في القلب", 59, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("C13", "critical", "ذبحة صدرية حادة", 60, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("C14", "critical", "الطفل بيتشنّج بقاله دقيقتين", 3, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("C15", "critical", "تشنجات شديدة عند طفل", 7, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("C16", "critical", "مفيش نبض والمريض لا يستجيب", 64, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("C17", "critical", "حادث دهس ونزيف شديد", 25, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("C18", "critical", "مضروب بسكينة في البطن وبينزف", 22, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("C19", "critical", "تسمم بعد ما شرب منظف", 19, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("C20", "critical", "حروق شديدة في الجسم", 33, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.TRAUMA, expected_review=False),

    # --- Negations (10 cases) ---
    BenchmarkCase("N01", "negation", "مفيش نزيف ولا غيبوبة", 30, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("N02", "negation", "مش عنده ضغط ولا سكر", 40, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("N03", "negation", "مفيش نزيف ولا غيبوبة، مجرد كدمة بسيطة", 32, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("N04", "negation", "ما فيش ألم في الصدر، صداع بسيط فقط", 35, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("N05", "negation", "لا يوجد كسر أو نزيف، التواء بسيط", 28, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("N06", "negation", "بدون إغماء وبلا تشنجات، برد ورشح", 25, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("N07", "negation", "لم يغمى عليه، خدش بسيط في الإيد", 22, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("N08", "negation", "غير مصاب بنزيف، كدمة في الركبة", 31, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("N09", "negation", "مفيش نزيف بس عنده كسر في الدراع", 34, expected_priority=Priority.HIGH, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("N10", "negation", "مفيش غيبوبة لكن عنده وجع في الصدر", 44, expected_priority=Priority.HIGH, expected_specialty=Specialty.CARDIO, expected_review=False),

    # --- Pediatric & elderly escalation (8 cases) ---
    BenchmarkCase("A01", "age_escalation", "كدمة بسيطة في الرجل", 7, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("A02", "age_escalation", "سخونية بسيطة وكحة خفيفة", 10, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("A03", "age_escalation", "كدمة بسيطة بعد وقعة", 72, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("A04", "age_escalation", "صداع بسيط ودوخة بسيطة", 68, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("A05", "age_escalation", "وجع في الصدر", 70, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("A06", "age_escalation", "كسر في الحوض", 75, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("A07", "age_escalation", "كسر في الدراع", 9, expected_priority=Priority.HIGH, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("A08", "age_escalation", "تنميل وضغط عالي", 67, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),

    # --- Ambiguous / empty fail-safe inputs (7 cases) ---
    BenchmarkCase("F01", "failsafe", "", 30, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("F02", "failsafe", "     ", 45, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("F03", "failsafe", "\n\t  ", 25, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("F04", "failsafe", "", 30, bleeding=True, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("F05", "failsafe", "مش كويس خالص ومش عارفين ماله", 40, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("F06", "failsafe", "الحقوني بسرعة يا جماعة", 35, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("F07", "failsafe", "حالة طارئة في البيت", 50, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=True),

    # --- Routine / non-urgent & standard urgent cases (10 cases) ---
    BenchmarkCase("R01", "routine", "كدمة بسيطة في الكتف", 30, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("R02", "routine", "صداع خفيف من الصبح", 27, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("R03", "routine", "برد ورشح وزكام", 33, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("R04", "routine", "مغص بسيط في البطن", 24, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("R05", "routine", "خدش بسيط في الصباع", 41, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("R06", "routine", "التواء في الكاحل", 29, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("R07", "routine", "سخونية خفيفة وكحة خفيفة", 36, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("R08", "routine", "غثيان وإسهال من امبارح", 31, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("R09", "urgent", "حادث تصادم سيارة", 35, expected_priority=Priority.HIGH, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("R10", "urgent", "وجع في الصدر وضغط عالي", 46, expected_priority=Priority.HIGH, expected_specialty=Specialty.CARDIO, expected_review=False),
]

# Backward-compatible alias for the 55-case development set.
BENCHMARK_CASES = DEV_BENCHMARK_CASES

# Separate held-out evaluation set of 24 fresh realistic Egyptian Arabic cases
# (including suffix-ش self-negated red flags and newly added critical triggers).
HELD_OUT_CASES = [
    # --- Suffix-ش self-negated red flags (6 cases) ---
    BenchmarkCase("H01", "suffix_sh", "مريض واقع ومبيتنفسش خالص", 52, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("H02", "suffix_sh", "الطفل ما بيتنفسش يا دكتور", 5, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("H03", "suffix_sh", "جدي مش بيتكلم فجأة", 70, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("H04", "suffix_sh", "مبيتكلمش وبقه اتعوج", 62, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("H05", "suffix_sh", "وقع على الأرض ومبيردش علينا", 44, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("H06", "suffix_sh", "الست ما بيردش ولا بيتحرك", 55, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),

    # --- New critical red flags (5 cases) ---
    BenchmarkCase("H07", "critical", "المريض قلبه واقف الحقونا", 63, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("H08", "critical", "طفل غرق في الترعة", 8, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("H09", "critical", "عامل اتكهرب في الشغل", 29, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.ICU, expected_review=False),
    BenchmarkCase("H10", "critical", "المريض بيرجع دم جامد", 48, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("H11", "critical", "إصابة ضرب نار في الشارع", 26, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.TRAUMA, expected_review=False),

    # --- Fresh clinical, negation, age, fail-safe, and routine cases (13 cases) ---
    BenchmarkCase("H12", "critical", "واحدة حامل بتنزف ودايخة", 28, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("H13", "critical", "مريض عنده سكتة دماغية ومش قادر يتكلم", 66, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("H14", "negation", "ما فيش غرق ولا اختناق، مجرد كحة خفيفة", 30, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("H15", "negation", "مفيش ضرب نار ولا نزيف، كدمة بسيطة", 34, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("H16", "negation", "بدون تشنجات وبلا إغماء، صداع بسيط", 27, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("H17", "negation", "مفيش نزيف لكن في حرق في الإيد", 31, expected_priority=Priority.HIGH, expected_specialty=Specialty.TRAUMA, expected_review=False),
    BenchmarkCase("H18", "age_escalation", "مغص بسيط ودوخة بسيطة", 74, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("H19", "age_escalation", "برد ورشح عند طفل", 6, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("H20", "age_escalation", "خفقان وضغط مرتفع", 69, expected_priority=Priority.CRITICAL, expected_specialty=Specialty.CARDIO, expected_review=False),
    BenchmarkCase("H21", "failsafe", "ابني شكله مش طبيعي النهاردة", 20, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("H22", "failsafe", "   \n  ", 50, expected_priority=Priority.HIGH, expected_specialty=Specialty.GENERAL, expected_review=True),
    BenchmarkCase("H23", "routine", "التهاب حلق وسخونية خفيفة", 25, expected_priority=Priority.MEDIUM, expected_specialty=Specialty.GENERAL, expected_review=False),
    BenchmarkCase("H24", "urgent", "سقوط وخبطة في الراس", 38, expected_priority=Priority.HIGH, expected_specialty=Specialty.TRAUMA, expected_review=False),
]


def _evaluate_suite(label: str, cases):
    total = len(cases)
    correct = 0
    critical_total = 0
    critical_under_triage = 0
    failures = []

    for case in cases:
        res = triage(
            case.text,
            age=case.age,
            bleeding=case.bleeding,
            unconscious=case.unconscious,
        )

        if case.expected_priority == Priority.CRITICAL:
            critical_total += 1
            if res.priority != Priority.CRITICAL:
                critical_under_triage += 1

        priority_ok = res.priority == case.expected_priority
        specialty_ok = (
            case.expected_specialty is None
            or res.specialty == case.expected_specialty
        )
        review_ok = (
            case.expected_review is None
            or res.needs_operator_review == case.expected_review
        )

        if priority_ok and specialty_ok and review_ok:
            correct += 1
        else:
            failures.append(
                f"{case.id} ({case.category}) {case.text!r}: "
                f"got ({res.priority.value}, {res.specialty.value}, review={res.needs_operator_review}), "
                f"expected ({case.expected_priority.value}, "
                f"{case.expected_specialty.value if case.expected_specialty else '*'}, "
                f"review={case.expected_review})"
            )

    accuracy = correct / total
    print(
        f"\n[Triage {label}] {correct}/{total} passed ({accuracy:.1%}) | "
        f"Critical cases: {critical_total} | Critical under-triage: {critical_under_triage}"
    )
    return accuracy, critical_total, critical_under_triage, failures


def test_egyptian_arabic_triage_benchmark_suite():
    """Development set (55 labeled cases): high accuracy & zero critical under-triage."""
    assert len(DEV_BENCHMARK_CASES) >= 50
    accuracy, critical_total, critical_under_triage, failures = _evaluate_suite(
        "Dev Set", DEV_BENCHMARK_CASES
    )
    assert critical_under_triage == 0, (
        f"Critical under-triage detected ({critical_under_triage}/{critical_total}): "
        + "; ".join(failures)
    )
    assert accuracy >= 0.95, (
        f"Dev set accuracy {accuracy:.1%} below 95%: " + "; ".join(failures)
    )
    assert not failures, "Dev set mismatches:\n" + "\n".join(failures)


def test_egyptian_arabic_triage_held_out_suite():
    """Held-out evaluation set (24 fresh cases): report honestly, assert zero critical under-triage."""
    assert 20 <= len(HELD_OUT_CASES) <= 25
    accuracy, critical_total, critical_under_triage, failures = _evaluate_suite(
        "Held-Out Set", HELD_OUT_CASES
    )
    assert critical_under_triage == 0, (
        f"Held-out critical under-triage ({critical_under_triage}/{critical_total}): "
        + "; ".join(failures)
    )
    assert accuracy >= 0.85, (
        f"Held-out accuracy {accuracy:.1%} below 85%: " + "; ".join(failures)
    )
