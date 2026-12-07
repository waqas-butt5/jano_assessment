"""Universal dimension bundles must not reset per-detail attempt counters."""
import pytest

from core.interview.baseline_interview import (
    BaselineInterviewEngine, BaselineInterviewService, BaselineModelDecision,
    BaselineSession, CoverageStatus, _initial_coverage_state,
)


@pytest.mark.parametrize('key,expected', [
    ('primary_symptom.severity_impact',
     ['current_problem_severity', 'current_problem_functional_impact']),
    ('primary_symptom.onset_course', ['current_problem_onset', 'current_problem_course']),
    ('primary_symptom.character_timing',
     ['current_problem_character', 'current_problem_timing_pattern']),
    ('primary_symptom.relieving_aggravating', ['relieving_factors', 'aggravating_factors']),
])
def test_combined_primary_target_uses_existing_counters_without_fanning_out_answers(key, expected):
    session=BaselineSession(coverage_state=_initial_coverage_state())
    decision=BaselineModelDecision(action='ask', next_question='Two related details?',
        next_target_id='combined_alias', asked_target_ids=['combined_alias'],
        new_coverage_targets=[dict(target_id='combined_alias', label='Combined detail',
            priority='P1', atom_key=key, question_hint='Two details?')],
        coverage_updates=[dict(target_id='combined_alias', status='known',
            value_summary='Only one component was actually answered.')])
    BaselineInterviewEngine._normalize_primary_dimension_bundles(session, decision)
    assert decision.next_target_id==expected[0]
    assert decision.asked_target_ids==expected
    assert not decision.new_coverage_targets and not decision.coverage_updates
    assert all(session.coverage_state[i].status==CoverageStatus.PENDING for i in expected)
    BaselineInterviewService._record_coverage_question(session, decision)
    assert all(session.coverage_atom_attempts[
        BaselineInterviewEngine._atom_key(session.coverage_state[i])]==1 for i in expected)


@pytest.mark.parametrize('key', [
    'primary_symptom.functional_impact',
    'primary_symptom.timing_pattern',
    'secondary_symptom.severity_impact',
    'flank_pain.severity_impact',
])
def test_single_dimensions_and_other_symptom_entities_are_not_collapsed(key):
    session=BaselineSession(coverage_state=_initial_coverage_state())
    decision=BaselineModelDecision(action='ask',next_question='A detail?',
        next_target_id='distinct_detail',new_coverage_targets=[
            dict(target_id='distinct_detail', label='Distinct detail',priority='P1',
                 atom_key=key,question_hint='A detail?')])
    BaselineInterviewEngine._normalize_primary_dimension_bundles(session, decision)
    assert decision.next_target_id=='distinct_detail'
    assert len(decision.new_coverage_targets)==1


def test_group_above_two_atoms_is_rephrased_not_truncated_or_counted_as_spoken():
    session=BaselineSession(coverage_state=_initial_coverage_state())
    service=object.__new__(BaselineInterviewService)
    service._engine=BaselineInterviewEngine
    decision=BaselineModelDecision(action='ask',next_target_id='current_problem_severity',
        asked_target_ids=['current_problem_severity','current_problem_functional_impact','relieving_factors'],
        next_question='An overlong group that must not be sliced into a partial sentence?')
    rewritten=service._enforce_question_burden(session,decision)
    assert rewritten.asked_target_ids==['current_problem_severity']
    assert rewritten.next_question=='How severe is it?'
    assert not session.coverage_atom_attempts
    assert rewritten.generation_warnings


def test_two_natural_details_remain_allowed():
    session=BaselineSession(coverage_state=_initial_coverage_state())
    service=object.__new__(BaselineInterviewService);service._engine=BaselineInterviewEngine
    decision=BaselineModelDecision(action='ask',next_target_id='current_problem_onset',
        asked_target_ids=['current_problem_onset','current_problem_course'],
        next_question='When did it begin, and how has it changed?')
    assert service._enforce_question_burden(session,decision).next_question==decision.next_question


def test_a_redefinition_cannot_discard_a_valid_existing_atomic_update():
    session=BaselineSession(coverage_state=_initial_coverage_state())
    decision=BaselineModelDecision(action='ask',next_target_id='current_problem_severity',
        next_question='How severe is it, and does it limit activities?',
        new_coverage_targets=[dict(target_id='current_problem_severity',label='Combined',
            priority='P1',atom_key='primary_symptom.severity_impact',question_hint='Two details?')],
        coverage_updates=[dict(target_id='current_problem_severity',status='known',
            value_summary='Patient rated severity five out of ten.',source_turn_ids=['P1'])])
    BaselineInterviewEngine._normalize_primary_dimension_bundles(session,decision)
    assert len(decision.coverage_updates)==1
    assert decision.coverage_updates[0].target_id=='current_problem_severity'
    assert session.coverage_state['current_problem_functional_impact'].status==CoverageStatus.PENDING


def test_active_symptom_gets_neutral_description_before_a_guessed_quality():
    session=BaselineSession(coverage_state=_initial_coverage_state())
    service=object.__new__(BaselineInterviewService);service._engine=BaselineInterviewEngine
    decision=BaselineModelDecision(action='ask',symptom_assessment_applicable=True,
        next_target_id='current_problem_duration', next_question='How long does the guessed quality last?')
    rewritten=service._enforce_initial_symptom_description(session,decision)
    assert rewritten.next_target_id=='current_problem_character'
    assert rewritten.next_question=='How would you describe what the main symptom feels like?'


@pytest.mark.parametrize('applicable',[False,None])
def test_symptom_free_or_undetermined_visit_is_not_forced_into_a_description(applicable):
    session=BaselineSession(coverage_state=_initial_coverage_state())
    service=object.__new__(BaselineInterviewService);service._engine=BaselineInterviewEngine
    decision=BaselineModelDecision(action='ask',symptom_assessment_applicable=applicable,
        next_target_id='medication_reconciliation',next_question='What medicines do you take?')
    assert service._enforce_initial_symptom_description(session,decision).next_target_id=='medication_reconciliation'


@pytest.mark.parametrize('status',['known','denied','unknown','refused','not_applicable'])
def test_supplied_or_unavailable_description_is_not_reopened(status):
    session=BaselineSession(coverage_state=_initial_coverage_state())
    session.coverage_state['current_problem_character'].status=CoverageStatus(status)
    service=object.__new__(BaselineInterviewService);service._engine=BaselineInterviewEngine
    decision=BaselineModelDecision(action='ask',symptom_assessment_applicable=True,
        next_target_id='current_problem_severity',next_question='How severe is it?')
    assert service._enforce_initial_symptom_description(session,decision).next_target_id=='current_problem_severity'


def test_actual_safety_question_still_precedes_description():
    session=BaselineSession(coverage_state=_initial_coverage_state())
    service=object.__new__(BaselineInterviewService);service._engine=BaselineInterviewEngine
    decision=BaselineModelDecision(action='ask',symptom_assessment_applicable=True,
        next_target_id='immediate_safety_screen',next_question='Are you in immediate difficulty?')
    assert service._enforce_initial_symptom_description(session,decision).next_target_id=='immediate_safety_screen'
