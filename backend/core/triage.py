"""TriageAgent: rule-based Arabic triage (Simple Reflex Agent).

The agent turns what the operator typed into a structured case:

    free Arabic text + age + bleeding + unconscious
        ->  specialty, priority, fail-safe review flags, and a one-line reason

It is deliberately rule-based, not machine learning: every decision has to be
explainable in one sentence during the defence, and the system has to run
offline.  There is no model, no training data and no black box here.

Pipeline
--------
1. ``normalize_arabic``  unify alef/ya/ta-marbuta forms, strip diacritics and
   punctuation, and drop the definite article, so "الإسعاف" and "اسعاف" match.
2. Negation-aware matching separates self-negated clinical red flags (e.g.
   "مش بيتنفس", "مش واعي", "مش حاسس بدراعي الشمال") from negated symptoms
   (e.g. "مفيش نزيف ولا غيبوبة", "مش عنده ضغط") within a configurable token
   window and respecting clause boundaries.
3. ``classify_specialty`` counts affirmed keyword hits per specialty.  Ties are
   broken by how critical the matched words are and only then by specialty order
   (Cardio > ICU > Trauma > General).
4. ``decide_priority`` applies condition-action rules, a fail-safe policy for
   empty or unrecognized inputs (never silently downgrading to MEDIUM), and the
   explicit two-step age escalation table:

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
from typing import Dict, List, Set, Tuple

from pydantic import Field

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


class TriageDecision(TriageResult):
    """Extended ``TriageResult`` with fail-safe review and negation metadata.

    Subclasses ``TriageResult`` so all downstream consumers expecting a
    ``TriageResult`` continue to work unchanged.
    """

    needs_operator_review: bool = False
    review_reason: str = ""
    negated_keywords: List[str] = Field(default_factory=list)


# --------------------------------------------------------------------------
# Arabic normalisation
# --------------------------------------------------------------------------
_DIACRITICS = re.compile(r"[ؗ-ًؚ-ْٰۖ-ۭ]")
_TATWEEL = "ـ"
_CLAUSE_SPLIT = re.compile(r"[،,.;؛\n\-/]+")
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
    if not cleaned:
        return ""
    words = []
    for word in cleaned.split(" "):
        # Drop the definite article so "الطوارئ" and "طوارئ" are the same word.
        if len(word) > 3 and word.startswith("ال"):
            word = word[2:]
        words.append(word)
    return " ".join(words)


# --------------------------------------------------------------------------
# Negation configuration (Arabic & Egyptian dialect)
# --------------------------------------------------------------------------
NEGATION_WINDOW = 4

_SINGLE_NEGATORS = frozenset({
    "مفيش",
    "مافيش",
    "مش",
    "موش",
    "لا",
    "ولا",
    "بدون",
    "بلا",
    "لم",
    "لن",
    "ليس",
    "ليست",
    "غير",
    "معندوش",
    "معندهاش",
    "معنديش",
    "دون",
    "منعدم",
    "معدوم",
    "انتفاء",
    "نفي",
})

_TWO_WORD_NEGATORS = frozenset({
    ("ما", "فيش"),
    ("ما", "في"),
    ("لا", "يوجد"),
    ("لا", "توجد"),
    ("لا", "يعاني"),
    ("لا", "تعاني"),
    ("لا", "يشتكي"),
    ("لا", "تشتكي"),
    ("ما", "عندوش"),
    ("ما", "عندهاش"),
    ("ما", "عنده"),
    ("ما", "عندها"),
    ("ما", "عنديش"),
    ("من", "غير"),
    ("خالي", "من"),
    ("خاليه", "من"),
})

_CLAUSE_BREAK_WORDS = frozenset({
    "لكن",
    "ولكن",
    "بس",
    "انما",
    "الا",
})

# Negation cues that can start a self-negated clinical red-flag phrase
# (where the *absence* of a vital sign or function IS the emergency).
_NEGATION_STARTERS = frozenset({
    "مش",
    "موش",
    "مفيش",
    "مافيش",
    "ما",
    "لا",
    "غير",
    "بدون",
    "بلا",
    "عدم",
})


# --------------------------------------------------------------------------
# Rule tables (all entries are already normalised via normalize_arabic)
# --------------------------------------------------------------------------
SPECIALTY_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    Specialty.TRAUMA.value: (
        "حادث",
        "حادثه",
        "تصادم",
        "كسر",
        "مكسور",
        "جرح",
        "جرح عميق",
        "نزيف",
        "نزيف شديد",
        "نزيف حاد",
        "نزيف داخلي",
        "نزيف حمل",
        "نزيف حامل",
        "نزيف مهبلي",
        "حامل بتنزف",
        "بتنزف",
        "بينزف",
        "سقوط",
        "سقوط من علو",
        "وقع من دور",
        "حرق",
        "حروق",
        "حرق شديد",
        "حروق شديده",
        "دهس",
        "عضه",
        "خبطه",
        "خبطه في راس",
        "ارتجاج",
        "طعنه",
        "مضروب بسكينه",
        "طلق ناري",
        "ضرب نار",
        "مضروب بنار",
        "مضروب بالنار",
        "رصاص",
        "بيرجع دم",
        "بترجع دم",
        "ترجيع دم",
        "قيء دموي",
        "صدمه",
    ),
    Specialty.CARDIO.value: (
        "قلب",
        "قلبه واقف",
        "صدر",
        "وجع في صدر",
        "وجع صدر",
        "الم في صدر",
        "الم صدر",
        "الم شديد في صدر",
        "ضغط",
        "ضغط عالي",
        "ضغط مرتفع",
        "جلطه",
        "نبض",
        "مفيش نبض",
        "ما فيش نبض",
        "نبضه واقف",
        "توقف قلب",
        "سكته قلبيه",
        "سكته دماغيه",
        "خفقان",
        "ذبحه",
        "نهجان",
        "عرق بارد",
        "تعرق بارد",
        "تنميل",
        "تنميل في دراع",
        "تنميل دراع",
        "تنميل شمال",
        "تنميل في وش",
        "تنميل نص جسم",
        "تنميل في ايد شمال",
        "مش حاسس بدراعي شمال",
        "مش حاسس بدراعه شمال",
        "مش حاسس بدراعي",
        "مش حاسس بدراعه",
        "مش حاسه بدراعها",
        "مش حاسس بايدي",
        "مش حاسس بايده",
        "مش حاسس بنص جسمه",
        "مش حاسس بنص جسمي",
        "شلل نصفي",
        "وشه اتعوج",
        "بقه اتعوج",
        "لسانه تقيل",
        "كلامه تقيل",
        "مش قادر يتكلم",
        "مش عارف يتكلم",
        "مش بيتكلم",
        "مبيتكلمش",
        "ما بيتكلمش",
    ),
    Specialty.ICU.value: (
        "تنفس",
        "يتنفس",
        "بيتنفس",
        "ضيق تنفس",
        "ضيق تنفس شديد",
        "صعوبه تنفس",
        "كتمه نفس",
        "غيبوبه",
        "اغماء",
        "اغمي عليه",
        "اغمي عليها",
        "مغمي عليه",
        "مغمي عليها",
        "فاقد وعي",
        "فاقده وعي",
        "فقدان وعي",
        "فقد وعي",
        "مش واعي",
        "مش واعيه",
        "غير واعي",
        "غير واعيه",
        "مش فايق",
        "مش فايقه",
        "مش بيرد",
        "مش بترد",
        "مبيردش",
        "ما بيردش",
        "لا يستجيب",
        "عدم استجابه",
        "تشنج",
        "تشنجات",
        "بيتشنج",
        "بتتشنج",
        "نوبه تشنج",
        "تشنج حراري",
        "صرع",
        "نوبه صرع",
        "اختناق",
        "بيتخنق",
        "بتتخنق",
        "مخنوق",
        "شرقان",
        "تسمم",
        "بلع سم",
        "جرعه زايده",
        "حاله حرجه",
        "مش بيتنفس",
        "مش بتتنفس",
        "مبيتنفسش",
        "ما بيتنفسش",
        "لا يتنفس",
        "مفيش نفس",
        "ما فيش نفس",
        "مش قادر يتنفس",
        "مش قادره تتنفس",
        "مش قادر ياخد نفسه",
        "مش قادره تاخد نفسها",
        "توقف نفس",
        "نفسه واقف",
        "نفسه مقطوع",
        "نفسه اتقطع",
        "ازرقاق",
        "وشه ازرق",
        "شفايفه زرقا",
        "غرق",
        "غرقان",
        "بيغرق",
        "اتكهرب",
        "كهرباء",
        "صعق كهربايي",
        "صدمه كهرباييه",
    ),
}

# Words/phrases that make a case CRITICAL on their own.
CRITICAL_KEYWORDS: Tuple[str, ...] = (
    # Unconsciousness / unresponsiveness
    "غيبوبه",
    "اغماء",
    "اغمي عليه",
    "اغمي عليها",
    "مغمي عليه",
    "مغمي عليها",
    "فاقد وعي",
    "فاقده وعي",
    "فقدان وعي",
    "فقد وعي",
    "مش واعي",
    "مش واعيه",
    "غير واعي",
    "غير واعيه",
    "مش فايق",
    "مش فايقه",
    "مش بيرد",
    "مش بترد",
    "مبيردش",
    "ما بيردش",
    "لا يستجيب",
    "عدم استجابه",
    # Airway / choking / respiratory arrest
    "مش بيتنفس",
    "مش بتتنفس",
    "مبيتنفسش",
    "ما بيتنفسش",
    "لا يتنفس",
    "مفيش نفس",
    "ما فيش نفس",
    "مش قادر يتنفس",
    "مش قادره تتنفس",
    "مش قادر ياخد نفسه",
    "مش قادره تاخد نفسها",
    "توقف نفس",
    "نفسه واقف",
    "نفسه مقطوع",
    "نفسه اتقطع",
    "اختناق",
    "بيتخنق",
    "بتتخنق",
    "مخنوق",
    "شرقان",
    "ضيق تنفس شديد",
    "ازرقاق",
    "وشه ازرق",
    "شفايفه زرقا",
    "غرق",
    "غرقان",
    "بيغرق",
    "اتكهرب",
    "كهرباء",
    "صعق كهربايي",
    "صدمه كهرباييه",
    # Seizures (adult & pediatric)
    "تشنج",
    "تشنجات",
    "بيتشنج",
    "بتتشنج",
    "نوبه تشنج",
    "تشنج حراري",
    "صرع",
    "نوبه صرع",
    # Cardiac & stroke red flags
    "جلطه",
    "ذبحه",
    "توقف قلب",
    "قلبه واقف",
    "سكته قلبيه",
    "سكته دماغيه",
    "مفيش نبض",
    "ما فيش نبض",
    "نبضه واقف",
    "عرق بارد",
    "تعرق بارد",
    "مش حاسس بدراعي شمال",
    "مش حاسس بدراعه شمال",
    "مش حاسس بدراعي",
    "مش حاسس بدراعه",
    "مش حاسه بدراعها",
    "مش حاسس بايدي",
    "مش حاسس بايده",
    "مش حاسس بنص جسمه",
    "مش حاسس بنص جسمي",
    "تنميل في دراع",
    "تنميل دراع",
    "تنميل شمال",
    "تنميل في وش",
    "تنميل نص جسم",
    "تنميل في ايد شمال",
    "شلل نصفي",
    "وشه اتعوج",
    "بقه اتعوج",
    "لسانه تقيل",
    "كلامه تقيل",
    "مش قادر يتكلم",
    "مش عارف يتكلم",
    "مش بيتكلم",
    "مبيتكلمش",
    "ما بيتكلمش",
    # Severe / obstetric bleeding & major trauma / poisoning
    "حامل بتنزف",
    "نزيف حمل",
    "نزيف حامل",
    "نزيف مهبلي",
    "نزيف شديد",
    "نزيف حاد",
    "نزيف داخلي",
    "بتنزف",
    "بينزف",
    "طعنه",
    "مضروب بسكينه",
    "طلق ناري",
    "ضرب نار",
    "مضروب بنار",
    "مضروب بالنار",
    "رصاص",
    "بيرجع دم",
    "بترجع دم",
    "ترجيع دم",
    "قيء دموي",
    "دهس",
    "سقوط من علو",
    "وقع من دور",
    "حرق شديد",
    "حروق شديده",
    "تسمم",
    "بلع سم",
    "جرعه زايده",
    "حاله حرجه",
)

# Words/phrases that make a case HIGH on their own.
HIGH_KEYWORDS: Tuple[str, ...] = (
    "الم شديد",
    "كسر",
    "مكسور",
    "حرق",
    "حروق",
    "جرح عميق",
    "نزيف",
    "تصادم",
    "حادث",
    "حادثه",
    "خبطه في راس",
    "ارتجاج",
    "صدر",
    "وجع في صدر",
    "وجع صدر",
    "الم في صدر",
    "الم صدر",
    "ضغط",
    "ضغط عالي",
    "ضغط مرتفع",
    "خفقان",
    "تنميل",
    "ضيق تنفس",
    "صعوبه تنفس",
    "كتمه نفس",
    "نهجان",
)

# Recognized routine / non-urgent complaints (explicitly MEDIUM, not ambiguous).
ROUTINE_KEYWORDS: Tuple[str, ...] = (
    "كدمه",
    "كدمات",
    "خدش",
    "جرح بسيط",
    "جرح سطحي",
    "صداع",
    "صداع خفيف",
    "صداع بسيط",
    "رشح",
    "برد",
    "زكام",
    "كحه",
    "كحه خفيفه",
    "سخونيه بسيطه",
    "سخونيه خفيفه",
    "حراره بسيطه",
    "حمي خفيفه",
    "مغص",
    "مغص بسيط",
    "تواء",
    "ملوي",
    "دوخه بسيطه",
    "غثيان",
    "اسهال",
    "الم خفيف",
    "الم بسيط",
    "وجع بسيط",
    "وجع خفيف",
    "احتقان",
    "تهاب حلق",
    "حساسيه بسيطه",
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


def _is_self_negated(keyword: str) -> bool:
    """True when the keyword itself starts with a negation token or Egyptian مـ...ـش circumfix."""
    first = keyword.split()[0]
    if first in _NEGATION_STARTERS:
        return True
    return first.startswith("م") and first.endswith("ش") and len(first) >= 5


def _find_phrase_spans(tokens: List[str], keyword: str) -> List[Tuple[int, int]]:
    parts = keyword.split()
    span = len(parts)
    spans: List[Tuple[int, int]] = []
    for index in range(len(tokens) - span + 1):
        if tokens[index:index + span] == parts:
            spans.append((index, index + span))
    return spans


def _is_negated_at(
    tokens: List[str], conj_tokens: List[str], start: int, window: int = NEGATION_WINDOW
) -> bool:
    """True when an active negation cue appears within ``window`` tokens before ``start``."""
    lower = max(0, start - window)
    for idx in range(start - 1, lower - 1, -1):
        tok = tokens[idx]
        ctok = conj_tokens[idx]

        # Contrast / clause boundary stops backward negation propagation.
        if tok in _CLAUSE_BREAK_WORDS or ctok in _CLAUSE_BREAK_WORDS:
            return False

        # "غير ان" ("however") is a contrast marker, not a symptom negator.
        if (tok == "غير" or ctok == "غير") and idx + 1 < start and tokens[idx + 1] == "ان":
            return False

        if tok in _SINGLE_NEGATORS or ctok in _SINGLE_NEGATORS:
            return True

        if idx >= 1:
            pair_raw = (tokens[idx - 1], tok)
            pair_conj = (conj_tokens[idx - 1], ctok)
            if pair_raw in _TWO_WORD_NEGATORS or pair_conj in _TWO_WORD_NEGATORS:
                return True

    return False


def _contains_phrase(tokens: List[str], keyword: str) -> bool:
    return bool(_find_phrase_spans(tokens, keyword))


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
    unique = list(dict.fromkeys(hits))
    return [hit for hit in unique
            if not any(_covers(other, hit) for other in unique)]


def _split_normalized_clauses(text: str) -> List[str]:
    """Split raw or normalized text into normalized clauses on punctuation."""
    if not text or not text.strip():
        return []
    clauses: List[str] = []
    for raw_clause in _CLAUSE_SPLIT.split(text):
        norm = normalize_arabic(raw_clause)
        if norm:
            clauses.append(norm)
    return clauses


def _match_with_negation(
    clauses: List[str], keywords: Tuple[str, ...]
) -> Tuple[List[str], List[str]]:
    """Return ``(affirmed_keywords, negated_keywords)`` across all clauses."""
    affirmed: List[str] = []
    negated: List[str] = []

    self_neg_keywords = [kw for kw in keywords if _is_self_negated(kw)]
    regular_keywords = [kw for kw in keywords if not _is_self_negated(kw)]

    for clause in clauses:
        tokens = clause.split()
        joined = [_strip_conjunction(token) for token in tokens]
        stripped = [_strip_prefix(token) for token in tokens]

        consumed: Set[int] = set()

        # 1. Self-negated red flags first (e.g. "مش بيتنفس", "مش واعي").
        for keyword in self_neg_keywords:
            spans = (
                _find_phrase_spans(tokens, keyword)
                or _find_phrase_spans(joined, keyword)
            )
            if spans:
                affirmed.append(keyword)
                for start, end in spans:
                    consumed.update(range(start, end))

        # 2. Regular symptom keywords: check every occurrence for negation.
        for keyword in regular_keywords:
            spans = _find_phrase_spans(tokens, keyword)
            if not spans:
                spans = _find_phrase_spans(joined, keyword)
            if not spans:
                spans = _find_phrase_spans(stripped, keyword)
            if not spans:
                continue

            saw_affirmed = False
            saw_negated = False
            for start, end in spans:
                if all(i in consumed for i in range(start, end)):
                    continue
                if _is_negated_at(tokens, joined, start):
                    saw_negated = True
                else:
                    saw_affirmed = True

            if saw_affirmed:
                affirmed.append(keyword)
            elif saw_negated:
                negated.append(keyword)

    affirmed_clean = _drop_subsumed(affirmed)
    affirmed_set = set(affirmed_clean)
    negated_clean = _drop_subsumed([kw for kw in negated if kw not in affirmed_set])
    return affirmed_clean, negated_clean


def _matches(normalized_text: str, keywords: Tuple[str, ...]) -> List[str]:
    """Return the affirmed (non-negated) keywords present in the text."""
    clauses = _split_normalized_clauses(normalized_text)
    affirmed, _ = _match_with_negation(clauses, keywords)
    return affirmed


def classify_specialty(normalized_text: str) -> Tuple[Specialty, List[str], Dict[str, int]]:
    """Pick the specialty whose affirmed keywords the text hits most often."""
    clauses = _split_normalized_clauses(normalized_text)
    hits_by_specialty: Dict[str, List[str]] = {
        specialty.value: [] for specialty in Specialty
    }
    for specialty, keywords in SPECIALTY_KEYWORDS.items():
        affirmed, _ = _match_with_negation(clauses, keywords)
        hits_by_specialty[specialty] = affirmed

    critical_hits, _ = _match_with_negation(clauses, CRITICAL_KEYWORDS)
    critical_set = set(critical_hits)
    scores = {name: len(hits) for name, hits in hits_by_specialty.items()}

    def rank(specialty: str) -> Tuple[int, int, int]:
        hits = hits_by_specialty.get(specialty, [])
        critical = len([h for h in hits if h in critical_set])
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
    raw_is_empty = not (normalized_text or "").strip()
    priority, rationale, age_effect, _, _, _ = _evaluate_priority(
        _split_normalized_clauses(normalized_text),
        age,
        bleeding,
        unconscious,
        raw_is_empty=raw_is_empty,
    )
    return priority, rationale, age_effect


def _evaluate_priority(
    clauses: List[str],
    age: int,
    bleeding: bool,
    unconscious: bool,
    raw_is_empty: bool = False,
) -> Tuple[Priority, str, str, bool, str, List[str]]:
    """Internal priority evaluator returning fail-safe review and negation info."""
    critical_hits, critical_neg = _match_with_negation(clauses, CRITICAL_KEYWORDS)
    high_hits, high_neg = _match_with_negation(clauses, HIGH_KEYWORDS)
    routine_hits, routine_neg = _match_with_negation(clauses, ROUTINE_KEYWORDS)

    all_negated = _drop_subsumed(critical_neg + high_neg + routine_neg)
    has_text = bool(clauses)
    needs_operator_review = False
    review_reason = ""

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
        if raw_is_empty or not has_text:
            needs_operator_review = True
            review_reason = "empty_input_with_flags"
    elif high_hits:
        base = Priority.HIGH
        rationale = "HIGH because " + ", ".join(high_hits)
    elif raw_is_empty:
        # Fail-safe: never silently default empty input to MEDIUM.
        base = Priority.HIGH
        needs_operator_review = True
        review_reason = "empty_input"
        rationale = "HIGH (fail-safe): empty case text requires operator review"
    elif routine_hits:
        base = Priority.MEDIUM
        rationale = "MEDIUM because routine symptom: " + ", ".join(routine_hits)
    elif all_negated:
        # Symptoms were explicitly negated and no positive complaint was stated:
        # do not false-positive escalate, but require operator confirmation.
        base = Priority.MEDIUM
        needs_operator_review = True
        review_reason = "only_negated_symptoms"
        rationale = (
            "MEDIUM (operator review required): only negated symptoms ("
            + ", ".join(all_negated)
            + "); confirm presenting complaint"
        )
    else:
        # Fail-safe: unrecognized / ambiguous text must not silently become MEDIUM.
        base = Priority.HIGH
        needs_operator_review = True
        review_reason = "unrecognized_symptoms"
        rationale = (
            "HIGH (fail-safe): unrecognized or ambiguous symptom text "
            "requires operator review"
        )

    # Explicit two-step age escalation (PROJECT_SPEC_v2.md section 3.2).
    # Do not age-escalate an artificial fail-safe fallback into CRITICAL out of nothing.
    age_effect = ""
    priority = base
    if not needs_operator_review:
        if base == Priority.MEDIUM and (age >= ELDERLY_AGE or age <= CHILD_AGE):
            priority = Priority.HIGH
            age_effect = f"age {age}: MEDIUM -> HIGH"
        elif base == Priority.HIGH and age >= ELDERLY_AGE:
            priority = Priority.CRITICAL
            age_effect = f"age {age}: HIGH -> CRITICAL"
        if age_effect:
            rationale = f"{rationale}; {age_effect}"
    elif review_reason == "only_negated_symptoms" and (age >= ELDERLY_AGE or age <= CHILD_AGE):
        priority = Priority.HIGH
        age_effect = f"age {age}: MEDIUM -> HIGH"
        rationale = f"{rationale}; {age_effect}"

    return priority, rationale, age_effect, needs_operator_review, review_reason, all_negated


def triage_patient(patient: PatientInput) -> TriageDecision:
    """Pure function: patient input in, structured triage decision out."""
    normalized = normalize_arabic(patient.case_text)
    clauses = _split_normalized_clauses(patient.case_text)

    # Specialty classification using clause-aware negation handling.
    hits_by_specialty: Dict[str, List[str]] = {
        specialty.value: [] for specialty in Specialty
    }
    negated_specialty: List[str] = []
    for specialty_name, keywords in SPECIALTY_KEYWORDS.items():
        affirmed, negated = _match_with_negation(clauses, keywords)
        hits_by_specialty[specialty_name] = affirmed
        negated_specialty.extend(negated)

    critical_hits, _ = _match_with_negation(clauses, CRITICAL_KEYWORDS)
    critical_set = set(critical_hits)
    scores = {name: len(hits) for name, hits in hits_by_specialty.items()}

    def rank(specialty_name: str) -> Tuple[int, int, int]:
        hits_list = hits_by_specialty.get(specialty_name, [])
        critical_count = len([h for h in hits_list if h in critical_set])
        order = len(SPECIALTY_ORDER) - SPECIALTY_ORDER.index(specialty_name)
        return (len(hits_list), critical_count, order)

    best = max(SPECIALTY_ORDER, key=rank)
    if scores.get(best, 0) == 0:
        specialty = Specialty.GENERAL
        hits: List[str] = []
    else:
        specialty = Specialty(best)
        hits = hits_by_specialty.get(best, [])

    (
        priority,
        rationale,
        age_effect,
        needs_operator_review,
        review_reason,
        priority_negated,
    ) = _evaluate_priority(
        clauses,
        patient.age,
        patient.bleeding,
        patient.unconscious,
        raw_is_empty=not (patient.case_text or "").strip(),
    )

    negated_keywords = _drop_subsumed(negated_specialty + priority_negated)

    # Operator-facing reason line, in the same words the card shows.
    parts = []
    if patient.bleeding:
        parts.append("bleeding")
    if patient.unconscious:
        parts.append("unconscious")
    if hits:
        parts.append(", ".join(hits[:3]))
    if needs_operator_review:
        parts.append("NEEDS OPERATOR REVIEW")
    reason_line = " + ".join(parts) if parts else "no signal"

    return TriageDecision(
        specialty=specialty,
        priority=priority,
        rationale=f"{reason_line} -> {priority.value} ({rationale})",
        matched_keywords=hits,
        age_effect=age_effect,
        normalized_text=normalized,
        specialty_scores=scores,
        needs_operator_review=needs_operator_review,
        review_reason=review_reason,
        negated_keywords=negated_keywords,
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
                    "needs_operator_review": getattr(result, "needs_operator_review", False),
                    "review_reason": getattr(result, "review_reason", ""),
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
