"""Physician HPI orientation is shared by generation and evidence/display repair."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from core.app.physician_summary import build_physician_summary_text
from core.app.summary_mapping import map_summary, summary_display_policy
from core.app.summary_review import SummaryDisplayRepair, SummaryEvidenceReview, review_summary
from core.interview.baseline_interview import (
    BaselineInterviewEngine, BaselineSummaryFact, SummaryDisplayGroup,
)
from core.interview.config import Settings
from core.interview.llm import load_prompt
from test_semantic_summary_groups import example
from test_summary_evidence_review import scene


def test_normal_generation_receives_physician_only_opening_policy():
    engine = BaselineInterviewEngine(object(), Settings(_env_file=None))
    policy = load_prompt("physician_hpi_opening.txt")
    assert policy in engine.summary_prompt
    assert "without inventing a comparison" in engine.summary_prompt
    assert "disappear into a medication-purpose fact" in engine.summary_prompt
    assert "PRIMARY presenting symptom and its" in policy
    assert "Chief complaint label includes the primary symptom" in policy
    assert "supported onset OR duration" in policy
    assert "cite the actual onset source" in policy
    assert "If onset is unknown, unasked or conflicting" in policy
    assert "symptom-free routine visit" in policy
    assert "A secondary pain score must not become" in policy


def test_hpi_orientation_is_not_suppressed_by_chief_complaint_deduplication():
    review_prompt = load_prompt("summary_evidence_review.txt")
    assert "HPI MUST separately open" in review_prompt
    assert "required orientation outranks de-duplication" in review_prompt
    assert "do not leave the only onset fact in chief_complaint" in review_prompt


def test_evidence_review_and_display_repair_use_same_policy_and_keep_patient_groups():
    state, session, output, review = scene()
    correct_physician = deepcopy(review.display_groups)
    review.display_groups[0].text += " Unsupported severe disease."
    review.display_groups.append(SummaryDisplayGroup(
        audience="patient", category="history_of_present_illness", fact_keys=["F1", "F2"],
        text="The rash itches, but you can sleep normally."))

    class FakeLLM:
        def __init__(self):
            self.calls = []

        def generate_structured(self, **kwargs):
            self.calls.append(kwargs)
            if kwargs["response_model"] is SummaryEvidenceReview:
                return review.model_copy(deep=True)
            return SummaryDisplayRepair(display_groups=correct_physician)

    llm = FakeLLM()
    result = review_summary(SimpleNamespace(llm=llm), session, state, output)
    assert len(llm.calls) == 2
    assert all(load_prompt("physician_hpi_opening.txt") in call["system_prompt"]
               for call in llm.calls)
    assert all("without inventing a comparison" in call["system_prompt"]
               and "disappear into a medication-purpose fact" in call["system_prompt"]
               for call in llm.calls)
    assert state["interview_data"]["summary_fact_review"]["status"] == "verified"
    assert "The rash itches, but you can sleep normally." in result.clinician_summary.patient_facing_summary


@pytest.mark.parametrize(("chief", "opening", "detail"), [
    ("Diarrhea.", "About 18 hours ago, diarrhea began.",
     "Five watery bowel movements; abdominal cramps rated 5/10."),
    ("Dysuria.", "Yesterday, stinging dysuria began and has remained unchanged.",
     "Increased urinary frequency; lower abdominal pain rated 5/10; bilateral side pain rated 3/10."),
    ("Low back pain.", "Four days prior to consultation, sore and achy low back pain began.",
     "Pain worsens with bending."),
    ("Dysuria.", "Dysuria is the presenting concern.", "Onset not provided."),
    ("Routine check-up.", "Presents for a routine check-up.", "No acute symptoms reported."),
])
def test_renderer_preserves_supported_opening_details_and_raw_sources(chief, opening, detail):
    state, summary = example()
    rows = [("chief_complaint", chief), ("history_of_present_illness", opening),
            ("history_of_present_illness", detail), ("pertinent_negatives", "No fever.")]
    summary.facts = [BaselineSummaryFact(category=category, statement=text,
        source_turn_ids=["P1"], status="reported", display_id=f"F{i}")
        for i, (category, text) in enumerate(rows)]
    summary.display_groups = []
    before = deepcopy(summary.facts)
    content = map_summary(state, summary)
    original = deepcopy(content)
    state["interview_data"]["summary_display_policy"] = summary_display_policy(state, summary, content)
    rendered = build_physician_summary_text(content, state)
    assert "History of present illness: " + opening in rendered
    assert detail in rendered
    assert "Pertinent negatives: No fever." in rendered
    assert summary.facts == before
    assert content == original


def test_timed_chief_can_orient_hpi_without_new_claims_or_mutating_sources():
    state, summary = example()
    summary.facts[0].statement = "Dysuria first noticed yesterday."
    summary.facts[0].history_element = "onset"
    summary.display_groups = []
    before = deepcopy(summary.facts)
    content = map_summary(state, summary)
    original = deepcopy(content)
    state['interview_data']['summary_display_policy'] = summary_display_policy(state, summary, content)
    rendered = build_physician_summary_text(content, state)
    assert "History of present illness: Dysuria first noticed yesterday." in rendered
    assert content == original and summary.facts == before
    content['subjective']['chief_complaint'] = []
    assert "History of present illness: Dysuria first noticed yesterday." not in build_physician_summary_text(content, state)
