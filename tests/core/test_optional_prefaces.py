"""Ordinary intake must not turn caring acknowledgements into medical advice."""
import pytest

from core.interview.baseline_interview import (
    BaselineInterviewService, BaselineModelDecision, BaselineSession,
    _initial_coverage_state,
)


@pytest.mark.parametrize('preface', [
    'Got it — sipping water sounds like a sensible thing to keep doing for now.',
    "That's reassuring — thank you.",
    'Good to hear the sips are staying down.',
    'You should continue drinking water.',
])
def test_optional_advice_or_reassurance_is_removed_without_slicing_the_question(preface):
    session=BaselineSession(coverage_state=_initial_coverage_state())
    decision=BaselineModelDecision(action='ask',next_target_id='current_problem_functional_impact',
        next_question=preface+' Has this kept you from your usual activities?',
        coverage_updates=[dict(target_id='current_problem_character',status='known',
            value_summary='Patient reported watery stool.',source_turn_ids=['P1'])])
    original=decision.coverage_updates[0].model_dump()
    BaselineInterviewService._neutralize_optional_prefaces(session,decision)
    assert decision.next_question=='Has this kept you from your usual activities?'
    assert decision.coverage_updates[0].model_dump()==original
    assert session.coverage_audit_log[-1]['optional_prefaces_removed']==[preface]


def test_separate_acknowledgement_can_be_dropped_but_never_the_question():
    session=BaselineSession(coverage_state=_initial_coverage_state())
    decision=BaselineModelDecision(action='ask',next_target_id='medication_reconciliation',
        acknowledgement="That's reassuring.",next_question='What medicines do you take?')
    BaselineInterviewService._neutralize_optional_prefaces(session,decision)
    assert decision.acknowledgement is None
    assert decision.next_question=='What medicines do you take?'


def test_genuine_care_and_a_question_about_prior_advice_remain():
    session=BaselineSession(coverage_state=_initial_coverage_state())
    text="I'm sorry you're uncomfortable. Has a clinician advised you to continue taking that medicine?"
    decision=BaselineModelDecision(action='ask',next_target_id='medication_reconciliation',
        next_question=text)
    BaselineInterviewService._neutralize_optional_prefaces(session,decision)
    assert decision.next_question==text
    assert not session.coverage_audit_log


def test_p0_safety_instructions_are_not_processed_by_the_presentation_filter():
    session=BaselineSession(coverage_state=_initial_coverage_state())
    text='You should alert the staff immediately if that happens. Are you having it now?'
    decision=BaselineModelDecision(action='ask',next_target_id='immediate_safety_screen',
        next_question=text)
    BaselineInterviewService._neutralize_optional_prefaces(session,decision)
    assert decision.next_question==text
    assert not session.coverage_audit_log
