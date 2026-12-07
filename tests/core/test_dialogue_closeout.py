"""Final-concerns replies are interpreted, not assumed to confirm closure."""
import pytest

from core.interview.baseline_interview import (
    BaselineInterviewEngine, BaselineInterviewService, BaselineModelDecision,
    BaselineSession, CoverageStatus, _initial_coverage_state,
)


def closeout_session(text, attempts=1):
    session = BaselineSession(coverage_state=_initial_coverage_state(),
        transcript=[dict(turn_id='P1', speaker='patient', text='My back hurts.'),
                    dict(turn_id='A1', speaker='assistant', text='Anything else for the clinician?'),
                    dict(turn_id='P2', speaker='patient', text=text)],
        last_question_target_id='final_additional_concerns', patient_turn_count=10)
    session.coverage_question_attempts['final_additional_concerns'] = attempts
    session.coverage_atom_attempts['consultation.additional_concerns'] = attempts
    return session


@pytest.mark.parametrize('kind,text', [
    ('additional_information', 'I stand all day at work.'),
    ('new_concern', 'I also want the doctor to review a report.'),
    ('uncertain', 'I cannot remember right now.'),
])
def test_reply_is_not_automatically_final_confirmation(kind, text):
    session = closeout_session(text)
    decision = BaselineModelDecision(action='present_summary', final_concerns_response=kind,
        coverage_updates=[dict(target_id='final_additional_concerns',
            status='known', value_summary=text, source_turn_ids=['P2'])])
    BaselineInterviewEngine.apply_coverage_decision(session, decision)
    target = session.coverage_state['final_additional_concerns']
    assert target.status == CoverageStatus.PARTIAL
    assert 'final_additional_concerns' in BaselineInterviewEngine.coverage_blockers(session)
    assert target.source_turn_ids == ['P2']


@pytest.mark.parametrize('kind,text,status', [
    ('no_additional_concerns', 'That covers what I wanted to discuss.', CoverageStatus.DENIED),
    ('refused', 'I would rather not answer.', CoverageStatus.REFUSED),
])
def test_semantic_closure_or_refusal_does_not_need_exact_phrase_matching(kind, text, status):
    session = closeout_session(text)
    BaselineInterviewEngine.apply_coverage_decision(session,
        BaselineModelDecision(action='present_summary', final_concerns_response=kind))
    assert session.coverage_state['final_additional_concerns'].status == status


def test_two_unclear_closing_attempts_stop_without_inventing_a_negative():
    session = closeout_session('I am still not sure.', attempts=2)
    BaselineInterviewEngine.apply_coverage_decision(session,
        BaselineModelDecision(action='present_summary', final_concerns_response='uncertain'))
    target = session.coverage_state['final_additional_concerns']
    assert target.status == CoverageStatus.UNKNOWN
    assert 'No explicit closeout confirmation' in target.value_summary


def test_unasked_final_target_cannot_be_resolved_even_by_present_summary():
    session = closeout_session('I have a cough.')
    session.last_question_target_id = 'current_problem_character'
    BaselineInterviewEngine.apply_coverage_decision(session,
        BaselineModelDecision(action='present_summary', final_concerns_response='no_additional_concerns',
            coverage_updates=[dict(target_id='final_additional_concerns', status='known',
                value_summary='No more concerns.', source_turn_ids=['P2'])]))
    assert session.coverage_state['final_additional_concerns'].status == CoverageStatus.PENDING


def test_alias_cannot_resolve_an_unasked_closeout_atom():
    session = closeout_session('My back hurts.')
    session.last_question_target_id = 'current_problem_character'
    decision = BaselineModelDecision(action='present_summary',
        new_coverage_targets=[dict(target_id='closing_alias', label='Other concerns',
            priority='P1', atom_key='consultation.additional_concerns',
            question_hint='Anything else?')],
        coverage_updates=[dict(target_id='closing_alias', status='known',
            source_turn_ids=['P2'], value_summary='No more concerns.')])
    BaselineInterviewEngine.apply_coverage_decision(session, decision)
    assert session.coverage_state['final_additional_concerns'].status == CoverageStatus.PENDING
    assert session.coverage_state['closing_alias'].status == CoverageStatus.PENDING


def test_a_retried_proposal_does_not_pretend_its_question_was_already_asked():
    session = closeout_session('My back hurts.')
    session.last_question_target_id = 'current_problem_character'
    proposal = BaselineModelDecision(action='ask',
        next_target_id='final_additional_concerns', next_question='Anything else?')
    BaselineInterviewEngine.apply_coverage_decision(session, proposal)
    assert session.last_question_target_id == 'current_problem_character'
    BaselineInterviewEngine.apply_coverage_decision(session,
        BaselineModelDecision(action='present_summary', final_concerns_response='no_additional_concerns',
            coverage_updates=[dict(target_id='final_additional_concerns',status='known',
                source_turn_ids=['P2'],value_summary='No more concerns.')]))
    assert session.coverage_state['final_additional_concerns'].status == CoverageStatus.PENDING
    BaselineInterviewService._record_coverage_question(session, proposal)
    assert session.last_question_target_id == 'final_additional_concerns'


def test_unknown_closeout_does_not_resolve_an_unanswered_safety_atom():
    session = closeout_session('I cannot recall.', attempts=2)
    BaselineInterviewEngine.apply_coverage_decision(session,
        BaselineModelDecision(action='present_summary', final_concerns_response='uncertain'))
    assert session.coverage_state['immediate_safety_screen'].status == CoverageStatus.PENDING
    assert 'immediate_safety_screen' in BaselineInterviewEngine.coverage_blockers(session)


@pytest.mark.parametrize('text,status', [
    ('No, nothing else.', CoverageStatus.DENIED),
    ('I stand all day at work.', CoverageStatus.UNKNOWN),
    ('I cannot remember right now.', CoverageStatus.UNKNOWN),
    ('No fever, but I have another concern.', CoverageStatus.UNKNOWN),
])
def test_turn_limit_records_unconfirmed_closure_honestly(text, status):
    session = closeout_session(text)
    BaselineInterviewService._resolve_final_concerns_at_turn_limit(session)
    assert session.coverage_state['final_additional_concerns'].status == status
