"""TriageAgent: rule-based Arabic triage (Simple Reflex Agent).

The agent turns what the operator typed into a structured case:

    free Arabic text + age + bleeding + unconscious
        ->  specialty, priority, and a one-line reason

It is deliberately rule-based, not machine learning: every decision has to be
explainable in one sentence during the defence, and the system has to run
offline.  There is no model, no training data and no black box here.

Pipeline
--------
1. ``normalize_arabic``  unify alef/ya/ta-marbuta forms, strip diacritics and
   punctuation, and drop the definite article, so "الإسعاف" and "اسعاف" match.
2. ``classify_specialty`` counts keyword hits per specialty.  Ties are broken
   by how critical the matched words are and only then by specialty order
   (Cardio > ICU > Trauma > General).  Chest pain is treated as a cardiac case
   until proven otherwise, and a breathing case still cannot fall into Trauma
   just because Trauma is listed first.
3. ``decide_priority`` applies the condition-action rules, then the explicit
   two-step age escalation table:

       MEDIUM -> HIGH      when age >= 65 or age <= 12
       HIGH   -> CRITICAL  when age >= 65   (elderly only)

   Age never decides a priority on its own and never invents a CRITICAL case
   out of nothing; it only moves a borderline case one tier.

The operator can override the priority in the UI before dispatch.  That
override is logged as a FIPA ``inform`` message from ``Operator`` to the
ambulance, so the audit trail shows the human decision too.
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from .fipa_acl import MessageBus, make_message
from .models import (
    AMBULANCE_ID,
    OPERATOR_ID,
    TRIAGE_AGENT_ID,
    EmergencyModel,
    FIPAMessage,
    PatientInput,
    Performative,
    Priority,
    Specialty,
    TriageResult,
)

# --------------------------------------------------------------------------
# Arabic normalisation
# --------------------------------------------------------------------------
_DIACRITICS = re.compile(r"[ؗ-ًؚ-ْٰۖ-ۭ]")
_TATWEEL = "ـ"
_PUNCTUATION = re.compile(r"[^\w\s؀-ۿ]")
_WHITESPACE = re.compile(r"\s+")

_ALEF_FORMS = {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"}
_OTHER_FORMS = {"ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه"}


def normalize_arabic(text: str) -> str:
    """Normalise Arabic text so keyword matching is spelling-insensitive."""
    if not text:
        return ""
    cleaned = _DIACRITICS.sub("", text)
    cleaned = cleaned.replace(_TATWEEL, "")
    for source, target in {**_ALEF_FORMS, **_OTHER_FORMS}.items():
        cleaned = cleaned.replace(source, target)
    cleaned = _PUNCTUATION.sub(" ", cleaned)
    cleaned = _WHITESPACE.sub(" ", cleaned).strip()
    words = []
    for word in cleaned.split(" "):
        # Drop the definite article so "الطوارئ" and "طوارئ" are the same word.
        if len(word) > 3 and word.startswith("ال"):
            word = word[2:]
        words.append(word)
    return " ".join(words)


# --------------------------------------------------------------------------
# Rule tables (all entries are already normalised)
# --------------------------------------------------------------------------
SPECIALTY_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    Specialty.TRAUMA.value: (
        "حادث",          # حادث
        "تصادم",     # تصادم
        "كسر",                 # كسر
        "جرح",                 # جرح
        "نزيف",           # نزيف
        "سقوط",           # سقوط
        "حرق",                 # حرق
        "دهس",                 # دهس
        "عضه",                 # عضة
        "خبطه",           # خبطة
        "طعنه",           # طعنة
        "صدمه",           # صدمة
    ),
    Specialty.CARDIO.value: (
        "قلب",                 # قلب
        "صدر",                 # صدر
        "ضغط",                 # ضغط
        "جلطه",           # جلطة
        "نبض",                 # نبض
        "خفقان",     # خفقان
        "ذبحه",           # ذبحة
        "نهجان",     # نهجان
    ),
    Specialty.ICU.value: (
        "تنفس",           # تنفس
        "يتنفس",          # يتنفس
        "بيتنفس",         # بيتنفس
        "غيبوبه",  # غيبوبة
        "اغماء",     # إغماء
        "تشنج",           # تشنج
        "اختناق",  # اختناق
        "تسمم",           # تسمم
        "حاله حرجه",  # حالة حرجة
        "مش بيتنفس",  # مش بيتنفس
        "مش قادر يتنفس",  # مش قادر يتنفس
        "توقف نفس",          # توقف نفس
    ),
}

# Words that make a case CRITICAL on their own.
CRITICAL_KEYWORDS: Tuple[str, ...] = (
    "غيبوبه",        # غيبوبة
    "مش بيتنفس",  # مش بيتنفس
    "مش قادر يتنفس",  # مش قادر يتنفس
    "حاله حرجه",  # حالة حرجة
    "تشنج",                    # تشنج
    "اختناق",        # اختناق
    "جلطه",                    # جلطة
    "ذبحه",                    # ذبحة
    "توقف نفس",  # توقف نفس
)

# Words that make a case HIGH on their own.
HIGH_KEYWORDS: Tuple[str, ...] = (
    "الم شديد",   # ألم شديد
    "كسر",                            # كسر
    "حرق",                            # حرق
    "جرح عميق",   # جرح عميق
    "تصادم",                # تصادم
    "حادث",                      # حادث
    "صدر",                            # صدر
    "ضغط",                            # ضغط
)

# Tie-break order, applied only when two specialties match equally often and
# with equally critical words.  ICU sits above Trauma on purpose: a breathing
# case belongs to ICU even if the text also says "حادث".
SPECIALTY_ORDER = (
    Specialty.CARDIO.value,
    Specialty.ICU.value,
    Specialty.TRAUMA.value,
    Specialty.GENERAL.value,
)

ELDERLY_AGE = 65
CHILD_AGE = 12


_PREFIXES = ("وال", "بال", "فال", "ال", "و", "ف", "ب")


def _strip_prefix(word: str) -> str:
    """Drop a leading conjunction or article: و/ف/ب/ال.

    Egyptian Arabic glues these onto the next word ("ومش بيتنفس" = "and he is
    not breathing"), so a keyword table has to look through them or the most
    important phrase in the case is missed.
    """
    for prefix in _PREFIXES:
        if word.startswith(prefix) and len(word) > len(prefix) + 1:
            return word[len(prefix):]
    return word


def _strip_conjunction(word: str) -> str:
    """Drop only a leading و/ف, so "ومش" reads as "مش" but "بيتنفس" stays whole."""
    for prefix in ("و", "ف"):
        if word.startswith(prefix) and len(word) > len(prefix) + 1:
            return word[len(prefix):]
    return word


def _contains_phrase(tokens: List[str], keyword: str) -> bool:
    parts = keyword.split()
    span = len(parts)
    for index in range(len(tokens) - span + 1):
        if tokens[index:index + span] == parts:
            return True
    return False


def _covers(longer: str, shorter: str) -> bool:
    """True when ``longer`` already says everything ``shorter`` says."""
    if longer == shorter:
        return False
    if _contains_phrase(longer.split(), shorter):
        return True
    if " " in shorter:
        return False
    # "بيتنفس" is matched as "يتنفس" after the prefix strip; the longer phrase
    # already carries that meaning, so the bare stem is not a second signal.
    return any(token.endswith(shorter) and token != shorter
               for token in longer.split())


def _drop_subsumed(hits: List[str]) -> List[str]:
    """Keep only the longest match when one keyword sits inside another.

    "مش بيتنفس" (not breathing) already contains "بيتنفس" (breathing).  Listing
    both says the case both breathes and does not, so the shorter one is dropped
    instead of being counted twice.
    """
    return [hit for hit in hits
            if not any(_covers(other, hit) for other in hits)]


def _matches(normalized_text: str, keywords: Tuple[str, ...]) -> List[str]:
    """Return the keywords present in the text (phrase and prefix aware)."""
    tokens = normalized_text.split()
    joined = [_strip_conjunction(token) for token in tokens]
    stripped = [_strip_prefix(token) for token in tokens]
    hits = []
    for keyword in keywords:
        if (_contains_phrase(tokens, keyword)
                or _contains_phrase(joined, keyword)
                or _contains_phrase(stripped, keyword)):
            hits.append(keyword)
    return _drop_subsumed(hits)


def classify_specialty(normalized_text: str) -> Tuple[Specialty, List[str], Dict[str, int]]:
    """Pick the specialty whose keywords the text hits most often."""
    hits_by_specialty: Dict[str, List[str]] = {
        specialty.value: [] for specialty in Specialty
    }
    for specialty, keywords in SPECIALTY_KEYWORDS.items():
        hits_by_specialty[specialty] = _matches(normalized_text, keywords)

    critical_hits = set(_matches(normalized_text, CRITICAL_KEYWORDS))
    scores = {name: len(hits) for name, hits in hits_by_specialty.items()}

    def rank(specialty: str) -> Tuple[int, int, int]:
        hits = hits_by_specialty.get(specialty, [])
        critical = len([h for h in hits if h in critical_hits])
        order = len(SPECIALTY_ORDER) - SPECIALTY_ORDER.index(specialty)
        return (len(hits), critical, order)

    best = max(SPECIALTY_ORDER, key=rank)
    if scores.get(best, 0) == 0:
        return Specialty.GENERAL, [], scores
    return Specialty(best), hits_by_specialty.get(best, []), scores


def decide_priority(
    normalized_text: str, age: int, bleeding: bool, unconscious: bool
) -> Tuple[Priority, str, str]:
    """Return (priority, rationale, age_effect)."""
    critical_hits = _matches(normalized_text, CRITICAL_KEYWORDS)
    high_hits = _matches(normalized_text, HIGH_KEYWORDS)

    if bleeding or unconscious or critical_hits:
        reasons = []
        if bleeding:
            reasons.append("bleeding = yes")
        if unconscious:
            reasons.append("unconscious = yes")
        if critical_hits:
            reasons.append("critical words: " + ", ".join(critical_hits))
        base = Priority.CRITICAL
        rationale = "CRITICAL because " + "; ".join(reasons)
    elif high_hits:
        base = Priority.HIGH
        rationale = "HIGH because " + ", ".join(high_hits)
    else:
        base = Priority.MEDIUM
        rationale = "MEDIUM: no critical or urgent keyword matched"

    # Explicit two-step age escalation (PROJECT_SPEC_v2.md section 3.2).
    age_effect = ""
    priority = base
    if base == Priority.MEDIUM and (age >= ELDERLY_AGE or age <= CHILD_AGE):
        priority = Priority.HIGH
        age_effect = f"age {age}: MEDIUM -> HIGH"
    elif base == Priority.HIGH and age >= ELDERLY_AGE:
        priority = Priority.CRITICAL
        age_effect = f"age {age}: HIGH -> CRITICAL"
    if age_effect:
        rationale = f"{rationale}; {age_effect}"
    return priority, rationale, age_effect


def triage_patient(patient: PatientInput) -> TriageResult:
    """Pure function: patient input in, structured case out."""
    normalized = normalize_arabic(patient.case_text)
    specialty, hits, scores = classify_specialty(normalized)
    priority, rationale, age_effect = decide_priority(
        normalized, patient.age, patient.bleeding, patient.unconscious
    )
    if not hits and not normalized:
        rationale = "no case text: defaulted to General, priority from the flags only"

    # Operator-facing reason line, in the same words the card shows.
    parts = []
    if patient.bleeding:
        parts.append("bleeding")
    if patient.unconscious:
        parts.append("unconscious")
    if hits:
        parts.append(", ".join(hits[:3]))
    reason_line = " + ".join(parts) if parts else "no signal"

    return TriageResult(
        specialty=specialty,
        priority=priority,
        rationale=f"{reason_line} -> {priority.value} ({rationale})",
        matched_keywords=hits,
        age_effect=age_effect,
        normalized_text=normalized,
        specialty_scores=scores,
    )


class TriageAgent:
    """Simple reflex agent: reads the case, sends the structured result on."""

    kind = "triage"
    agent_id = TRIAGE_AGENT_ID

    def __init__(self, bus: MessageBus, ambulance_id: str = AMBULANCE_ID) -> None:
        self.bus = bus
        self.ambulance_id = ambulance_id
        self.bus.register(self.agent_id)
        self.last_result: TriageResult | None = None
        self.acknowledged = False

    # ------------------------------------------------------------- messages
    def on_message(self, message: FIPAMessage) -> None:
        if message.performative == Performative.INFORM and message.content.get("accepted"):
            self.acknowledged = True

    def dispatch_case(self, patient: PatientInput, step: int, conversation_id: str,
                      emergency: EmergencyModel) -> Tuple[TriageResult, FIPAMessage]:
        """Triage the case and send it to the ambulance as a FIPA ``request``."""
        result = self.last_result = emergency.triage or triage_patient(patient)
        message = make_message(
            Performative.REQUEST,
            self.agent_id,
            self.ambulance_id,
            {
                "case": {
                    "node_id": emergency.node,
                    "specialty": result.specialty.value,
                    "priority": result.priority.value,
                    "age": emergency.age,
                    "bleeding": emergency.bleeding,
                    "unconscious": emergency.unconscious,
                    "matched_keywords": result.matched_keywords,
                    "rationale": result.rationale,
                    "age_effect": result.age_effect,
                    "operator_override": emergency.operator_override,
                },
                "patient": {
                    "case_text": patient.case_text,
                    "age": patient.age,
                    "bleeding": patient.bleeding,
                    "unconscious": patient.unconscious,
                },
            },
            conversation_id,
            step,
        )
        self.bus.send(message)
        return result, message


def operator_override_message(
    previous: Priority, updated: Priority, step: int, conversation_id: str, reason: str = ""
) -> FIPAMessage:
    """The audit message written when the operator changes the priority by hand."""
    return make_message(
        Performative.INFORM,
        OPERATOR_ID,
        AMBULANCE_ID,
        {
            "event": "priority_override",
            "previous": previous.value if isinstance(previous, Priority) else str(previous),
            "updated": updated.value if isinstance(updated, Priority) else str(updated),
            "reason": reason,
        },
        conversation_id,
        step,
    )
