"""General clinician feedback: symptom order, bounded warmth, full check-up history."""
import pytest

from core.interview.baseline_interview import (
    BaselineInterviewEngine, BaselineSession, CoveragePriority, CoverageStatus,
    PREFERRED_SYMPTOM_TARGET_ORDER, _initial_coverage_state,
)
from core.interview.llm import load_prompt
from test_interview_engine import engine, ASK


def test_fallback_prefers_description_before_associated_symptoms_but_safety_first():
    session=BaselineSession(coverage_state=_initial_coverage_state())
    session.coverage_state['chief_concern'].status=CoverageStatus.KNOWN
    blockers=BaselineInterviewEngine.coverage_blockers(session)
    assert blockers[0]=='immediate_safety_screen'
    assert [i for i in blockers if i in PREFERRED_SYMPTOM_TARGET_ORDER]==list(PREFERRED_SYMPTOM_TARGET_ORDER)
    assert blockers[-1]=='final_additional_concerns'
    session.coverage_state['current_problem_character'].status=CoverageStatus.KNOWN
    session.coverage_state['current_problem_location_distribution'].status=CoverageStatus.NOT_APPLICABLE
    session.locked_coverage_atoms.add('primary_symptom.severity')
    blockers=BaselineInterviewEngine.coverage_blockers(session)
    assert 'current_problem_character' not in blockers
    assert 'current_problem_location_distribution' not in blockers
    assert 'current_problem_severity' not in blockers


@pytest.mark.parametrize('new',[True,False])
def test_checkup_promotes_missing_histories_for_new_and_returning_patients(new):
    interview,llm=engine([ASK])
    session=BaselineSession(patient_context=dict(sex='F',pregnancy_status='not_pregnant'),
        transcript=[dict(turn_id='P1',speaker='patient',text="I'm here for a routine wellness check-up.")],
        is_new_patient=new,patient_turn_count=1)
    interview.model.decide(session)
    policy=llm.calls[0][1]['routine_checkup_history_policy']
    assert policy['active']
    assert len(policy['required_domain_target_ids'])==7
    for key in ('reproductive_history','relevant_social_history','relevant_family_history'):
        assert session.coverage_state[key].priority==CoveragePriority.P1
        assert key in BaselineInterviewEngine.coverage_blockers(session)
    assert llm.calls[0][1]['preferred_symptom_target_order']==list(PREFERRED_SYMPTOM_TARGET_ORDER)


def test_wellness_policy_preserves_existing_answers_and_safety_priority():
    state=_initial_coverage_state();family=state['relevant_family_history']
    family.status=CoverageStatus.KNOWN;family.source_turn_ids=['R1'];family.value_summary='Supplied family history.'
    state['relevant_social_history'].priority=CoveragePriority.P0
    session=BaselineSession(patient_context={'sex':'F'},coverage_state=state)
    BaselineInterviewEngine.require_routine_checkup_history(session)
    BaselineInterviewEngine.require_routine_checkup_history(session)
    assert family.status==CoverageStatus.KNOWN and family.source_turn_ids==['R1']
    assert 'relevant_family_history' not in BaselineInterviewEngine.coverage_blockers(session)
    assert state['relevant_social_history'].priority==CoveragePriority.P0
    assert len(session.coverage_audit_log)==1


@pytest.mark.parametrize('profile',[{'sex':'M'},{'patient':{'sex':'male'}}])
def test_male_profile_does_not_make_obgyn_a_required_question(profile):
    session=BaselineSession(patient_context=profile,coverage_state=_initial_coverage_state())
    required=BaselineInterviewEngine.require_routine_checkup_history(session)
    assert 'reproductive_history' not in required


def test_acute_complaint_does_not_force_all_wellness_histories():
    interview,llm=engine([ASK])
    session=BaselineSession(patient_context={'sex':'F'},patient_turn_count=1,
        transcript=[dict(turn_id='P1',speaker='patient',text='It hurts when I pee.')])
    interview.model.decide(session)
    assert not llm.calls[0][1]['routine_checkup_history_policy']['active']
    assert session.coverage_state['relevant_family_history'].priority==CoveragePriority.P2


def test_focus_only_lists_unresolved_meaningful_primary_symptom_dimensions():
    interview,llm=engine([ASK])
    state=_initial_coverage_state()
    state['current_problem_character'].status=CoverageStatus.KNOWN
    state['current_problem_character'].source_turn_ids=['P1']
    state['current_problem_location_distribution'].status=CoverageStatus.NOT_APPLICABLE
    session=BaselineSession(patient_context={'sex':'M'},coverage_state=state,
        patient_turn_count=1,transcript=[
            dict(turn_id='P1',speaker='patient',text='I have a dull discomfort.')])
    session.locked_coverage_atoms.add('primary_symptom.functional_impact')
    interview.model.decide(session)
    focus=llm.calls[0][1]['current_symptom_focus']
    ids=[t['target_id'] for t in focus['unresolved_dimensions']]
    assert ids[0]=='current_problem_severity'
    assert 'current_problem_character' not in ids
    assert 'current_problem_location_distribution' not in ids
    assert 'current_problem_functional_impact' not in ids
    assert 'secondary symptom' in focus['instruction']


def test_prompt_keeps_care_brief_safety_first_and_pregnancy_preloaded():
    prompt=load_prompt('baseline_decision_tracked.txt')
    assert 'Character → Location/distribution → Intensity/functional impact' in prompt
    assert 'Alleviating factors → Aggravating factors → Associated symptoms' in prompt
    assert 'Never delay safety to finish the sequence.' in prompt
    assert 'not as a fixed' in prompt and 'every answer' in prompt
    assert 'never ask the patient whether they are pregnant' in ' '.join(prompt.lower().split())
    assert 'Count separately answerable details' in prompt
    assert 'Acknowledgements and question premises must be just as factual' in prompt
