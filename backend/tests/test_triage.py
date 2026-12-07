"""TriageAgent: Arabic rules, tie-break and the two-step age table."""

from __future__ import annotations

from core.models import PatientInput, Priority, Specialty
from core.triage import normalize_arabic, triage_patient


def triage(text: str, age: int = 30, bleeding: bool = False,
           unconscious: bool = False):
    return triage_patient(PatientInput(node_id="N22", case_text=text, age=age,
                                       bleeding=bleeding, unconscious=unconscious))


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
