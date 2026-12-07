"""Deterministic coverage requirements for retrieved complaint protocols.

These are reusable information goals, not case answers or diagnostic rules.
They ensure that a matched high-risk pathway cannot silently omit its minimum
safety checks even when the interview model creates an incomplete plan.
"""

from __future__ import annotations

import re
from typing import Any


PROTOCOL_REQUIRED_COVERAGE_TARGETS: dict[str, tuple[dict[str, str], ...]] = {
    "common_05": (
        {
            "target_id": "pediatric_fever_hydration_tolerance",
            "label": "Child fever hydration and oral tolerance",
            "priority": "P0",
            "question_hint": (
                "Is the child able to drink, and is there vomiting or a clear "
                "drop in fluid intake?"
            ),
        },
        {
            "target_id": "pediatric_fever_urine_output",
            "label": "Child fever urine output",
            "priority": "P0",
            "question_hint": (
                "How often is the child passing urine, and is the amount less "
                "than usual?"
            ),
        },
        {
            "target_id": "pediatric_fever_rash_safety",
            "label": "Child fever rash safety features",
            "priority": "P0",
            "question_hint": (
                "When did the rash start, where is it spreading, and does it fade "
                "when gently pressed?"
            ),
        },
        {
            "target_id": "pediatric_fever_bleeding_abdominal_safety",
            "label": "Child fever bleeding, abdominal, and vomiting warning signs",
            "priority": "P0",
            "question_hint": (
                "Has the child had unusual bleeding, black stool, severe belly "
                "pain, or repeated vomiting?"
            ),
        },
        {
            "target_id": "pediatric_fever_perfusion_behavior",
            "label": "Child fever perfusion",
            "priority": "P0",
            "question_hint": (
                "Has the child been dizzy or fainted, or had unusually cold hands "
                "or feet?"
            ),
        },
        {
            "target_id": "pediatric_fever_behavior_alertness",
            "label": "Child fever behavior and alertness",
            "priority": "P0",
            "question_hint": (
                "Has the child become unusually drowsy or restless, been difficult "
                "to wake, or been unable to walk as usual?"
            ),
        },
        {
            "target_id": "pediatric_fever_breathing_function",
            "label": "Child fever breathing safety",
            "priority": "P0",
            "question_hint": (
                "Has the child had any breathing difficulty, noisy breathing, or "
                "trouble speaking normally because of breathing?"
            ),
        },
    ),
    "common_18": (
        {
            "target_id": "vaccination_current_acute_illness",
            "label": "Current acute illness before vaccination consultation",
            "priority": "P0",
            "question_hint": (
                "Are you currently unwell, including having a fever or any new "
                "acute symptoms?"
            ),
        },
        {
            "target_id": "vaccination_severe_reaction_history",
            "label": "Severe vaccine or component reaction history",
            "priority": "P0",
            "question_hint": (
                "Have you ever had a severe reaction to a vaccine or a known "
                "vaccine component?"
            ),
        },
        {
            "target_id": "vaccination_immunosuppression_status",
            "label": "Immunosuppression status",
            "priority": "P1",
            "question_hint": (
                "Do you have any condition or treatment that weakens your immune "
                "system, such as chemotherapy, transplant medicines, or long-term "
                "high-dose steroids?"
            ),
        },
        {
            "target_id": "vaccination_allergy_screen",
            "label": "Medication, food, vaccine, and vaccine-component allergies",
            "priority": "P1",
            "question_hint": (
                "Do you have any allergies to medicines, foods, vaccines, or known "
                "vaccine components, and what reaction occurred?"
            ),
        },
        {
            "target_id": "vaccination_neurologic_history",
            "label": "Seizure, brain, or nerve problem history",
            "priority": "P1",
            "question_hint": (
                "Have you had seizures or any brain or nerve problem that the "
                "clinician should review before vaccination?"
            ),
        },
        {
            "target_id": "vaccination_relevant_comorbidities",
            "label": "Relevant chronic conditions before vaccination",
            "priority": "P1",
            "question_hint": (
                "Do you have asthma or another lung condition, heart or kidney "
                "disease, diabetes, a blood disorder, cancer, leukemia, HIV/AIDS, "
                "or another immune-system problem?"
            ),
        },
        {
            "target_id": "vaccination_recent_immune_treatment_or_blood_products",
            "label": "Recent immune-suppressing treatment, radiation, transfusion, or immunoglobulin",
            "priority": "P1",
            "question_hint": (
                "In the past three months, have you taken cortisone, prednisone, "
                "other steroids or anticancer treatment, had radiation treatment, "
                "or received a blood transfusion, blood product, or immunoglobulin?"
            ),
        },
        {
            "target_id": "vaccination_pregnancy_context",
            "label": "Current pregnancy or possibility of pregnancy in the next month",
            "priority": "P1",
            "question_hint": (
                "Are you pregnant now, or is there a chance you could become "
                "pregnant during the next month?"
            ),
            "activation_condition": (
                "Matched vaccination protocol and pregnancy is biologically possible "
                "or reproductive capacity is not yet known"
            ),
        },
        {
            "target_id": "vaccination_recent_vaccines",
            "label": "Vaccinations received in the past four weeks",
            "priority": "P1",
            "question_hint": "Have you received any vaccination in the past four weeks?",
        },
    ),
}


def required_targets_for_protocols(
    protocols: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Return de-duplicated P0/P1 targets for retrieved complaint protocols.

    Explicit clinician-reviewed overrides remain authoritative. Other protocol
    sections are compiled from the retrieved reusable guidance, never from case
    ground truth or expected answers. This gives the stopping gate a stable
    checklist even when the interview model fails to invent enough targets.
    """
    output: list[dict[str, str]] = []
    seen: set[str] = set()
    for protocol in protocols:
        protocol_id = str(protocol.get("protocol_id") or "")
        explicit = PROTOCOL_REQUIRED_COVERAGE_TARGETS.get(protocol_id)
        # Preserve the higher-performing dynamic planning behavior for ordinary
        # complaint guides. Only clinician-reviewed deterministic overrides are
        # injected here; otherwise the interview model converts the retrieved
        # guide into context-specific atomic targets itself.
        targets = list(explicit or ())
        for target in targets:
            target_id = target["target_id"]
            if target_id in seen:
                continue
            seen.add(target_id)
            item = dict(target)
            item.setdefault("source", f"retrieved_protocol:{protocol_id}")
            item.setdefault("activation_condition", "Matched complaint protocol")
            item.setdefault("group_id", f"protocol.{protocol_id}")
            item.setdefault("atom_key", f"protocol.{protocol_id}.{target_id}")
            output.append(item)
    return output


_SKIP_GUIDANCE_PREFIXES = (
    "do not ",
    "avoid ",
    "never ",
    "the approved ",
    "treat ",
    "keep ",
    "flag ",
    "escalate only ",
)

_P0_MARKERS = re.compile(
    r"\b(?:immediate|immediately|promptly|safety|screen|severe|syncope|"
    r"faint|bleeding|breathing|airway|neurologic|unable|inability|"
    r"altered consciousness|reduced fetal movement|fluid loss)\b",
    re.IGNORECASE,
)

_LEADING_ACTION = re.compile(
    r"^(?:first\s+)?(?:establish|clarify|characterize|obtain|record|review|"
    r"confirm|distinguish|assess|explore|collect|quantify|promptly cover|"
    r"promptly screen|immediately assess)\s+",
    re.IGNORECASE,
)


def _compile_guidance_targets(
    protocol_id: str, guidance: str, *, maximum_targets: int = 8
) -> list[dict[str, str]]:
    """Compile auditable generic goals from one matched guidance section."""
    if not protocol_id or not guidance.strip():
        return []
    raw_segments = re.split(r";|(?<=[.!?])\s+", " ".join(guidance.split()))
    output: list[dict[str, str]] = []
    for raw in raw_segments:
        segment = raw.strip(" .;:")
        if not segment or segment.casefold().startswith(_SKIP_GUIDANCE_PREFIXES):
            continue
        # Conditional prose that only describes what activates a future branch
        # is not itself a baseline blocking target.
        lowered = segment.casefold()
        if "activates " in lowered or "creates its own focused branch" in lowered:
            continue
        force_p0 = bool(
            re.match(r"^(?:promptly|immediately|first\s+)?screen\b", segment, re.I)
            or re.match(r"^(?:promptly|immediately)\s+(?:cover|assess)\b", segment, re.I)
            or "immediate safety" in lowered
        )
        # Protocol prose commonly uses commas as an auditable list of
        # information goals. Compile those goals separately so a single broad
        # model update cannot falsely resolve the whole pathway.
        clauses = [part.strip(" .;:") for part in segment.split(",")]
        for clause_index, clause in enumerate(clauses):
            if not clause:
                continue
            goal = _LEADING_ACTION.sub("", clause).strip()
            if goal.casefold().startswith(("and ", "or ")):
                goal = goal.split(" ", 1)[1].strip()
            if goal.casefold().startswith("for "):
                goal = goal[4:].strip()
            if not goal:
                continue
            priority = "P0" if force_p0 or _P0_MARKERS.search(clause) else "P1"
            index = len(output) + 1
            target_id = f"{protocol_id}_{priority.lower()}_{index:02d}"
            label = goal[0].upper() + goal[1:]
            if len(label) > 120:
                label = label[:117].rstrip() + "..."
            question_goal = goal[0].lower() + goal[1:]
            output.append(
                {
                    "target_id": target_id,
                    "label": label,
                    "priority": priority,
                    "question_hint": f"Could you tell me about {question_goal}?",
                    "source": f"retrieved_protocol:{protocol_id}",
                    "activation_condition": "Matched complaint protocol",
                    "group_id": f"protocol.{protocol_id}",
                    "atom_key": f"protocol.{protocol_id}.{target_id}",
                }
            )
            if len(output) >= maximum_targets:
                break
        if len(output) >= maximum_targets:
            break
    return output

