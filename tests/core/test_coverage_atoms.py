"""Regression checks for atom-level coverage tracking in the HTTP interview core."""

import pytest

from core.interview.baseline_interview import (
    BaselineAction,
    BaselineClinicianSummary,
    BaselineInterviewEngine,
    BaselineInterviewService,
    BaselineModelDecision,
    BaselineSession,
    BaselineSummaryOutput,
    CoveragePriority,
    CoverageStatus,
    CoverageTarget,
    PhysicianSummarySection,
    _initial_coverage_state,
)


# 功能：构造带有稳定原子标识的最小覆盖目标，供回归测试复用。
def _target(target_id: str, atom_key: str, question: str) -> CoverageTarget:
    return CoverageTarget(
        target_id=target_id,
        label=target_id.replace("_", " ").title(),
        priority=CoveragePriority.P1,
        question_hint=question,
        group_id="test_group",
        atom_key=atom_key,
    )


# 功能：验证通用覆盖框架将常见复合信息拆成可独立完成的原子。
def test_generic_coverage_state_uses_independent_atoms():
    state = _initial_coverage_state()

    expected_split_atoms = {
        "current_problem_onset",
        "current_problem_course",
        "current_problem_duration",
        "current_problem_timing_pattern",
        "current_problem_severity",
        "current_problem_functional_impact",
        "aggravating_factors",
        "relieving_factors",
        "previous_episodes",
        "treatment_tried",
        "allergies",
        "allergy_reaction_details",
        "relevant_medical_history",
        "relevant_surgical_history",
        "relevant_social_history",
        "relevant_exposure_history",
    }
    removed_composites = {
        "current_problem_onset_course",
        "current_problem_severity_impact",
        "aggravating_relieving_factors",
        "previous_episodes_treatment",
        "allergy_reactions",
        "relevant_social_exposure",
    }

    assert expected_split_atoms <= set(state)
    assert removed_composites.isdisjoint(state)
    assert all(target.atom_key for target in state.values())
    assert len({target.atom_key for target in state.values()}) == len(state)


# 功能：验证组合提问只回答其中一项时，不会错误完成同组的其他原子。
def test_partial_grouped_answer_updates_only_supported_atom():
    state = _initial_coverage_state()
    session = BaselineSession(
        coverage_state=state,
        transcript=[{"turn_id": "P1", "speaker": "patient", "message": "It started yesterday."}],
    )
    decision = BaselineModelDecision(
        action=BaselineAction.ASK,
        acknowledgement="Thank you.",
        next_question="Has it changed since yesterday?",
        next_target_id="current_problem_course",
        asked_target_ids=["current_problem_course"],
        coverage_updates=[
            {
                "target_id": "current_problem_onset",
                "status": "known",
                "value_summary": "Started yesterday.",
                "source_turn_ids": ["P1"],
            }
        ],
    )

    BaselineInterviewEngine.apply_coverage_decision(session, decision)

    assert state["current_problem_onset"].status == CoverageStatus.KNOWN
    assert state["current_problem_course"].status == CoverageStatus.PENDING


def test_direct_question_can_omit_acknowledgement():
    decision = BaselineModelDecision(action='ask', next_question='When did it start?')
    assert decision.acknowledgement is None


def test_second_attempt_does_not_inject_a_stock_explanation():
    service = object.__new__(BaselineInterviewService)
    service._engine = BaselineInterviewEngine
    session = BaselineSession(coverage_state=_initial_coverage_state(),
                             coverage_atom_attempts={'primary_symptom.onset': 1})
    decision = BaselineModelDecision(action='ask', next_target_id='current_problem_onset',
                                     next_question='Did it start today or earlier?')
    result = service._enforce_second_attempt_explanation(session, decision)
    assert result.acknowledgement is None
    assert service._attempt_aware_acknowledgement(session, 'current_problem_onset', 'Thank you.') == ''


def test_meaningful_contextual_explanation_is_preserved():
    service = object.__new__(BaselineInterviewService)
    service._engine = BaselineInterviewEngine
    session = BaselineSession(coverage_state=_initial_coverage_state(),
                             coverage_atom_attempts={'primary_symptom.onset': 1})
    decision = BaselineModelDecision(action='ask', next_target_id='current_problem_onset',
        acknowledgement='The timing helps clarify the change you mentioned.', next_question='Was that before or after lunch?')
    assert service._enforce_second_attempt_explanation(session, decision).acknowledgement == decision.acknowledgement


def test_name_suffix_and_shared_group_do_not_merge_different_symptoms():
    state = _initial_coverage_state()
    secondary = _target("headache_severity", "headache.severity", "How severe is the headache?")
    secondary.status = CoverageStatus.KNOWN
    secondary.source_turn_ids = ["P1"]
    secondary.group_id = state["current_problem_severity"].group_id
    state[secondary.target_id] = secondary
    session = BaselineSession(coverage_state=state)
    changes = [{"target_id": secondary.target_id}]
    BaselineInterviewEngine._synchronize_coverage_aliases(session, changes)
    assert state["current_problem_severity"].status == CoverageStatus.PENDING


def test_exact_same_atom_key_still_synchronizes_aliases():
    state = _initial_coverage_state()
    alias = _target("primary_pain_score", "primary_symptom.severity", "How severe is it?")
    alias.status = CoverageStatus.KNOWN
    alias.source_turn_ids = ["P1"]
    state[alias.target_id] = alias
    session = BaselineSession(coverage_state=state)
    BaselineInterviewEngine._synchronize_coverage_aliases(session, [{"target_id": alias.target_id}])
    assert state["current_problem_severity"].status == CoverageStatus.KNOWN


@pytest.mark.parametrize("status,has_evidence,expected", [
    ("denied", True, "not_applicable"), ("denied", False, "pending"),
    ("unknown", True, "pending"), ("refused", True, "pending"),
    ("partial", True, "pending"), ("known", True, "pending"),
])
def test_reaction_dependency_requires_explicit_evidenced_allergy_denial(status, has_evidence, expected):
    state = _initial_coverage_state()
    state["allergies"].status = CoverageStatus(status)
    state["allergies"].source_turn_ids = ["P1"] if has_evidence else []
    session = BaselineSession(coverage_state=state)
    changes = []
    BaselineInterviewEngine._apply_coverage_dependencies(session, changes)
    assert state["allergy_reaction_details"].status.value == expected
    assert state["relevant_medical_history"].status == CoverageStatus.PENDING
    if expected == "not_applicable":
        assert state["allergy_reaction_details"].source_turn_ids == ["P1"]
        assert changes[0]["dependency_source"] == "allergies"


def test_later_allergy_disclosure_reopens_only_derived_reaction_exclusion():
    state = _initial_coverage_state()
    state["allergies"].status = CoverageStatus.DENIED
    state["allergies"].source_turn_ids = ["P1"]
    session = BaselineSession(coverage_state=state)
    changes = []
    BaselineInterviewEngine._apply_coverage_dependencies(session, changes)
    state["allergies"].status = CoverageStatus.CONFLICTING
    state["allergies"].source_turn_ids.append("P2")
    BaselineInterviewEngine._apply_coverage_dependencies(session, changes)
    assert state["allergy_reaction_details"].status == CoverageStatus.PENDING
    assert state["allergy_reaction_details"].inapplicable_due_to is None
    assert changes[-1]["dependency_reopened"] == "allergies"


# 功能：验证一个组合问题会分别计数其中每个实际询问的原子。
def test_grouped_question_counts_each_atom_once():
    session = BaselineSession(
        coverage_state={
            "fever": _target("fever", "associated.fever", "Any fever?"),
            "vomiting": _target(
                "vomiting", "associated.vomiting", "Any vomiting?"
            ),
        }
    )
    decision = BaselineModelDecision(
        action=BaselineAction.ASK,
        acknowledgement="Thank you.",
        next_question="Have you had fever or vomiting?",
        next_target_id="fever",
        asked_target_ids=["fever", "vomiting"],
    )

    BaselineInterviewService._record_coverage_question(session, decision)

    assert session.coverage_question_attempts == {"fever": 1, "vomiting": 1}
    assert session.coverage_atom_attempts == {
        "associated.fever": 1,
        "associated.vomiting": 1,
    }


# 功能：验证语义相同的重复目标在达到重试上限后会作为同一原子锁定。
def test_duplicate_targets_for_one_atom_lock_together():
    session = BaselineSession(
        coverage_state={
            "pain_score": _target(
                "pain_score", "primary_symptom.severity", "How severe is the pain?"
            ),
            "pain_intensity": _target(
                "pain_intensity",
                "primary_symptom.severity",
                "How intense is the pain?",
            ),
        },
        coverage_atom_attempts={"primary_symptom.severity": 2},
    )

    BaselineInterviewEngine._lock_exhausted_coverage_targets(session)

    assert session.locked_coverage_targets == {"pain_score", "pain_intensity"}
    assert "primary_symptom.severity" in session.locked_coverage_atoms


# 功能：验证组合问题中的已锁定次要原子不会继续出现在患者可见文本中。
def test_locked_secondary_atom_is_removed_from_grouped_question():
    service = object.__new__(BaselineInterviewService)
    service._engine = BaselineInterviewEngine
    session = BaselineSession(
        coverage_state={
            "fever": _target("fever", "associated.fever", "Have you had a fever?"),
            "vomiting": _target(
                "vomiting", "associated.vomiting", "Have you vomited?"
            ),
        },
        locked_coverage_atoms={"associated.vomiting"},
    )
    decision = BaselineModelDecision(
        action=BaselineAction.ASK,
        acknowledgement="Thank you.",
        next_question="Have you had a fever or vomiting?",
        next_target_id="fever",
        asked_target_ids=["fever", "vomiting"],
    )

    result = service._enforce_attempt_limit_selection(session, decision)

    assert result.next_question == "Have you had a fever?"
    assert result.asked_target_ids == ["fever"]


# 功能：验证所有已提供的前置测量会确定性进入患者确认版和医生Objective摘要。
def test_summary_repair_preserves_supplied_baseline_measurements():
    summary = BaselineSummaryOutput(
        clinician_summary=BaselineClinicianSummary(
            patient_summary_points=[f"Recorded fact {index}." for index in range(1, 6)],
            chief_concern="Cough",
            concise_narrative="Patient reports cough.",
            physician_summary_sections=[
                PhysicianSummarySection(heading="Consultation context", points=["Intake completed."]),
                PhysicianSummarySection(heading="Subjective - Chief concern", points=["Cough."]),
                PhysicianSummarySection(heading="Subjective - History of present illness", points=["Cough reported."]),
                PhysicianSummarySection(heading="Objective", points=["Temperature 36.7 °C."]),
                PhysicianSummarySection(heading="Safety and handoff", points=["No flag recorded."]),
            ],
        )
    )
    session = BaselineSession(transcript=[
        {"turn_id": "M1", "speaker": "device", "device": "blood_pressure_monitor",
         "measurements": {"systolic_bp": 110, "diastolic_bp": 70}},
        {"turn_id": "M2", "speaker": "device", "device": "pulse_oximeter",
         "measurements": {"spo2": 97, "heart_rate": 92}},
        {"turn_id": "M3", "speaker": "device", "device": "thermometer",
         "measurements": {"temperature_c": 36.7}},
    ])

    repaired = BaselineInterviewEngine._repair_summary_quality_locally(summary, session)
    patient_text = " ".join(repaired.clinician_summary.patient_summary_points)
    objective = next(section for section in repaired.clinician_summary.physician_summary_sections
                     if section.heading == "Objective")
    objective_text = " ".join(objective.points)

    assert "110/70 mmHg" in patient_text and "97%" in patient_text and "36.7 °C" in patient_text
    assert "110/70 mmHg" in objective_text and "97%" in objective_text and "36.7 °C" in objective_text
