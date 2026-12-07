"""General conversation safeguards; no case-specific clinical rules."""
import json

from core.interview.baseline_interview import (
    BaselineInterviewEngine, BaselineInterviewService, BaselineModelDecision,
    BaselineSession, CoverageStatus, _initial_coverage_state,
)
from core.interview.config import Settings


def session():
    s = BaselineSession(coverage_state=_initial_coverage_state(), transcript=[
        dict(turn_id='P1', speaker='patient', text='I came for a routine health review.')])
    s.coverage_state['chief_concern'].status = CoverageStatus.KNOWN
    s.coverage_state['chief_concern'].source_turn_ids = ['P1']
    s.coverage_state['chief_concern'].value_summary = s.transcript[0]['text']
    return s


def test_symptom_free_planning_does_not_remove_safety_or_background():
    s = session()
    d = BaselineModelDecision(action='ask', next_question='Do you take any medicines?',
                             symptom_assessment_applicable=False)
    BaselineInterviewEngine.apply_coverage_decision(s, d)
    assert s.coverage_state['current_problem_onset'].status == CoverageStatus.NOT_APPLICABLE
    assert s.coverage_state['immediate_safety_screen'].status == CoverageStatus.PENDING
    assert s.coverage_state['medication_reconciliation'].status == CoverageStatus.PENDING
    assert s.coverage_state['final_additional_concerns'].status == CoverageStatus.PENDING
    assert 'denial' in s.coverage_state['current_problem_onset'].value_summary


def test_later_active_symptom_reopens_only_derived_inapplicable_targets():
    s = session()
    BaselineInterviewEngine.apply_coverage_decision(s, BaselineModelDecision(
        action='ask', next_question='Any other concern?', symptom_assessment_applicable=False))
    s.coverage_state['medication_reconciliation'].status = CoverageStatus.REFUSED
    BaselineInterviewEngine.apply_coverage_decision(s, BaselineModelDecision(
        action='ask', next_question='When did the symptom start?', symptom_assessment_applicable=True))
    assert s.coverage_state['current_problem_onset'].status == CoverageStatus.PENDING
    assert s.coverage_state['medication_reconciliation'].status == CoverageStatus.REFUSED


def test_forced_wording_uses_context_and_does_not_apply_model_state_changes():
    class Writer:
        def generate_structured(self, **kw):
            p = json.loads(kw['user_prompt'])
            assert p['task'] == 'phrase_one_required_information_goal'
            return BaselineModelDecision(action='ask', next_target_id=p['target']['target_id'],
                next_question='What medicines or supplements do you take?',
                coverage_updates=[dict(target_id='medication_reconciliation', status='known')])
    e = BaselineInterviewEngine(Writer(), Settings(_env_file=None))
    s = session()
    assert e.word_coverage_question(s, s.coverage_state['medication_reconciliation']) == 'What medicines or supplements do you take?'
    assert s.coverage_state['medication_reconciliation'].status == CoverageStatus.PENDING


def test_bad_internal_hint_is_not_spoken_on_wording_failure():
    class Broken:
        def generate_structured(self, **kw):
            raise ValueError('invalid output')
    e = BaselineInterviewEngine(Broken(), Settings(_env_file=None))
    s = session()
    t = s.coverage_state['relevant_medical_history']
    t.question_hint = 'Review medical/surgical history before closeout'
    text = e.word_coverage_question(s, t)
    assert text.endswith('?') and 'closeout' not in text and 'Review medical' not in text
    assert s.summary_generation_warnings


def test_terminal_atom_cannot_be_selected_again():
    s = session()
    s.coverage_state['current_problem_onset'].status = CoverageStatus.UNKNOWN
    service = object.__new__(BaselineInterviewService)
    service._engine = BaselineInterviewEngine
    d = BaselineModelDecision(action='ask', next_question='When did it begin?',
                             next_target_id='current_problem_onset')
    result = service._enforce_attempt_limit_selection(s, d)
    assert result.next_target_id != 'current_problem_onset'


def test_measurement_presence_uses_metric_and_numeric_equivalence():
    t = dict(measurements=dict(oxygen_saturation=99.0, pulse_rate=80.0))
    text = 'Your oxygen saturation was 99%, and pulse was 80 beats per minute.'
    assert BaselineInterviewEngine._measurement_values_are_visible(text, t)
    partial = 'Your pulse was 99 beats per minute.'
    assert 'oxygen_saturation' in BaselineInterviewEngine._missing_visible_measurements(partial, t)
    bp = dict(measurements=dict(systolic_bp=112.0, diastolic_bp=74.0))
    assert BaselineInterviewEngine._measurement_values_are_visible('Blood pressure 112/74 mmHg', bp)
