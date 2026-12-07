from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any


_SECTION_PATTERN = re.compile(
    r"(?ms)^(\d+)\.\s+([^\n]+)\n(.*?)(?=^\d+\.\s+|\Z)"
)

# These terms route to a protocol section; they are not clinical rules and are
# never shown to the patient. Multi-word phrases naturally receive more weight.
_ROUTING_TERMS: dict[int, tuple[str, ...]] = {
    1: (
        "painful urination", "urinary frequency", "burns when i pee",
        "burning when i pee", "pain when peeing", "pain passing urine",
        "burning urination", "need to pee often", "urinary urgency",
        "going to the bathroom often", "dysuria", "urination", "bladder",
        "flank pain", "pee",
    ),
    2: (
        "difficulty breathing", "hard to breathe", "cannot catch my breath",
        "can't catch my breath", "out of breath", "get winded", "winded",
        "short of breath", "breathlessness", "chest feels tight",
        "whistling when i breathe", "whistling breath", "productive cough",
        "dry cough", "wheeze", "cough", "asthma", "phlegm", "sputum",
    ),
    3: (
        "medication refill", "medicine refill", "prescription refill",
        "renew my medicine", "running out of medicine", "running out of medication",
        "maintenance medicine", "swollen feet", "puffy ankles",
        "ankle swelling", "foot swelling", "legs are swelling", "edema",
        "refill",
    ),
    4: (
        "acute gastroenteritis", "loose stools", "loose stool", "watery stools",
        "watery bowel movements", "stomach bug", "upset stomach",
        "throwing up", "cannot keep fluids down", "can't keep fluids down",
        "diarrhea", "vomiting", "dehydration",
    ),
    5: (
        "child has a fever", "child feels hot", "temperature keeps coming back",
        "on and off fever", "high temperature", "child fever",
        "pediatric fever", "feverish child", "febrile", "fever",
    ),
    6: (
        "pain in upper abdomen", "pain above my belly button",
        "burning in my stomach", "stomach burns", "pain after eating",
        "sour taste", "acid taste", "upper stomach", "epigastric",
        "heartburn", "acid reflux", "regurgitation",
    ),
    7: (
        "annual physical", "routine physical", "general physical",
        "routine check", "health screening", "blood work", "lab tests",
        "blood chemistry", "laboratory request", "lab request",
        "general check-up", "wellness check", "checkup",
    ),
    8: (
        "scratched by a cat", "bitten by a dog", "animal wound",
        "saliva on the wound", "animal scratch", "animal bite", "cat scratch",
        "dog bite", "rabies", "scratched", "bitten", "scratch", "bite",
    ),
    9: (
        "my head is aching", "pain in my head", "throbbing head",
        "pressure in my head", "head is pounding", "headache", "head pain",
        "migraine",
    ),
    10: (
        "my back is hurting", "hurt my back lifting", "pain in my waist",
        "waist pain", "lumbar pain", "low back pain", "lower back pain",
        "lower back", "back pain", "lifting injury",
    ),
    11: (
        "itchy bumps", "red patches", "skin irritation", "skin breakout",
        "broke out in bumps", "itchy red bumps", "skin rash", "itchy skin",
        "dermatitis", "hives", "rashes", "rash",
    ),
    12: (
        "pink eye", "bloodshot eye", "eye is bloodshot", "sticky eye",
        "pus from my eye", "eye feels gritty", "feels gritty", "eye irritation",
        "eye is red", "red eye",
        "eye redness", "eye discharge", "conjunctivitis",
    ),
    13: (
        "my ear hurts", "ear hurts", "pain in my ear", "ear feels blocked",
        "child pulling at ear", "pain in his right ear", "pain in her right ear",
        "pain in the ear", "ear pain", "earache", "ear discharge",
    ),
    14: (
        "world is spinning", "feel lightheaded", "feeling unsteady",
        "off balance", "feel faint", "feeling giddy", "everything is spinning",
        "room is spinning", "dizziness", "dizzy", "vertigo",
    ),
    15: (
        "throat hurts", "hurts to swallow", "scratchy throat",
        "pain when swallowing", "hurts when i swallow", "throat’s been sore",
        "throat's been sore", "painful swallowing", "sore throat", "throat pain",
    ),
    16: (
        "antenatal check", "prenatal checkup", "pregnancy wellness",
        "expecting a baby", "baby moving less", "maternal wellness",
        "pregnancy check", "prenatal", "pregnant", "gestational",
    ),
    17: (
        "heart beating fast", "rapid heartbeat", "racing pulse",
        "skipped beats", "pounding heart", "heart has been racing",
        "heart racing", "palpitations", "heart pounding", "fluttering",
    ),
    18: (
        "hepatitis shot", "hepatitis b shot", "get a shot", "need a booster",
        "low antibody", "vaccine dose", "immunization",
        "hepatitis b vaccine", "vaccination consultation", "antibody level",
        "vaccination", "vaccine", "booster",
    ),
    19: (
        "rash has not gone away", "rash hasn't gone away", "rash not improving",
        "follow-up for rash", "follow up for rash", "review my lab results",
        "return visit", "persistent rash", "rash is still", "came back",
        "uploaded laboratory", "uploaded lab", "laboratory results", "lab results",
    ),
    20: (
        "broke out in bumps after eating", "broke out after eating", "bumps after food",
        "allergic reaction after a meal", "rash after food",
        "itchy red bumps after eating", "rash after eating", "rash after a meal",
        "after eating chicken", "after a meal", "food reaction",
    ),
    21: (
        "period is very heavy", "soaking through pads", "soaking pads",
        "heavy menstrual flow", "always tired", "low energy",
        "weak for two weeks", "heavy menstrual bleeding", "heavy periods",
        "heavy period", "unusually tired", "fatigue",
    ),
}


def parse_protocol_library(library_text: str) -> dict[int, dict[str, str]]:
    """Parse numbered sections from the auditable complaint protocol library."""
    sections: dict[int, dict[str, str]] = {}
    for match in _SECTION_PATTERN.finditer(library_text.strip()):
        protocol_id = int(match.group(1))
        heading = match.group(2).strip().rstrip(":")
        body = match.group(3).strip()
        if ":" in heading:
            title, first_guidance = heading.split(":", 1)
            heading = title.strip()
            body = f"{first_guidance.strip()} {body}".strip()
        sections[protocol_id] = {
            "protocol_id": f"common_{protocol_id:02d}",
            "title": heading,
            "guidance": " ".join(body.split()),
        }
    return sections


_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def _normalized_tokens(value: str) -> list[str]:
    return _TOKEN_PATTERN.findall(
        value.casefold().replace("’", "'").replace("‘", "'")
    )


def _best_fuzzy_ratio(text: str, phrase: str) -> float:
    """Find a conservative token-window similarity for spelling/word-form drift."""
    phrase_tokens = _normalized_tokens(phrase)
    text_tokens = _normalized_tokens(text)
    if not phrase_tokens or not text_tokens:
        return 0.0
    # Very short single words create unsafe matches (for example bite/site).
    if len(phrase_tokens) == 1 and len(phrase_tokens[0]) < 6:
        return 0.0

    target = " ".join(phrase_tokens)
    token_count = len(phrase_tokens)
    best = 0.0
    for window_size in range(max(1, token_count - 1), token_count + 2):
        if window_size > len(text_tokens):
            continue
        for start in range(0, len(text_tokens) - window_size + 1):
            candidate = " ".join(text_tokens[start : start + window_size])
            ratio = SequenceMatcher(None, target, candidate).ratio()
            if ratio > best:
                best = ratio
    threshold = 0.88 if len(phrase_tokens) == 1 else 0.86
    return best if best >= threshold else 0.0


def _phrase_score(text: str, phrase: str, *, allow_fuzzy: bool = True) -> float:
    pattern = rf"(?<![a-z0-9]){re.escape(phrase.casefold())}(?![a-z0-9])"
    if re.search(pattern, text):
        return float(max(1, len(phrase.split())))
    if not allow_fuzzy:
        return 0.0
    ratio = _best_fuzzy_ratio(text, phrase)
    if ratio == 0.0:
        return 0.0
    # Fuzzy evidence is deliberately weaker than an exact phrase match.
    return max(0.5, len(_normalized_tokens(phrase)) * ratio * 0.8)


def retrieve_relevant_protocols(
    library_text: str,
    *,
    patient_text: str,
    context_text: str = "",
    patient_context: dict[str, Any] | None = None,
    max_protocols: int = 2,
) -> list[dict[str, Any]]:
    """Return only complaint sections supported by current patient context."""
    if max_protocols < 1:
        return []
    primary = patient_text.casefold()
    context = context_text.casefold()
    profile = patient_context or {}
    nested_patient = profile.get("patient") or {}
    pregnancy_status = str(profile.get("pregnancy_status") or nested_patient.get("pregnancy_status") or "").strip().casefold()
    sections = parse_protocol_library(library_text)
    ranked: list[tuple[float, float, int]] = []
    for protocol_number, phrases in _ROUTING_TERMS.items():
        primary_score = sum(_phrase_score(primary, phrase) for phrase in phrases)
        # Longitudinal context can be large and contains many incidental terms.
        # Keep it exact-only; fuzzy matching is reserved for patient wording.
        context_score = sum(
            _phrase_score(context, phrase, allow_fuzzy=False)
            for phrase in phrases
        )
        if protocol_number == 16 and patient_context is not None and pregnancy_status != "pregnant":
            # A string such as not_pregnant, an old record, or a quoted example
            # must not be mistaken for a current structured pregnancy fact.
            context_score = 0
        if primary_score == 0 and context_score == 0:
            continue
        # When the current disclosure already matches a complaint, a single
        # incidental term in the longitudinal record is too weak to add a
        # second protocol. Stronger historical matches may still surface a
        # relevant concurrent pathway.
        if primary_score == 0 and primary and context_score < 2:
            continue
        ranked.append((primary_score * 10 + context_score, primary_score, protocol_number))
    ranked.sort(key=lambda item: (-item[0], -item[1], item[2]))

    output: list[dict[str, Any]] = []
    for score, primary_score, protocol_number in ranked:
        section = sections.get(protocol_number)
        if not section:
            continue
        output.append(
            {
                **section,
                "match_score": round(score, 3),
                "matched_current_disclosure": primary_score > 0,
            }
        )
        if len(output) >= max_protocols:
            break
    wellness_disclosure = any(_phrase_score(primary, phrase) > 0 for phrase in _ROUTING_TERMS[7])
    if pregnancy_status == "pregnant" and wellness_disclosure and 16 in sections:
        # Known current pregnancy modifies a wellness visit even when the
        # patient never repeats that profile fact in the chief concern.
        maternal = {
            **sections[16],
            "match_score": 1.0,
            "matched_current_disclosure": any(_phrase_score(primary, phrase) > 0 for phrase in _ROUTING_TERMS[16]),
            "matched_patient_context": True,
            "context_reason": "Current pregnancy_status=pregnant with a wellness/check-up concern.",
        }
        retained = [item for item in output if item["protocol_id"] != maternal["protocol_id"]]
        output = retained[:max_protocols - 1] + [maternal]
    return output
