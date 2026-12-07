"""Audience-specific brevity never deletes structured evidence or invents negatives."""
from copy import deepcopy
import pytest

from core.app.physician_summary import build_physician_summary_text
from core.app.summary_mapping import (apply_patient_display, map_summary,
                                      repair_summary_mapping, summary_display_policy)
from core.interview.baseline_interview import (BaselineClinicianSummary, BaselineInterviewEngine,
    BaselineSession, BaselineSummaryFact, BaselineSummaryOutput, PhysicianSummarySection)


def example():
    state = dict(summary_history=[], measurements=[dict(metric='heart_rate', value=88,
        unit='beats/min', source='device', measured_at='2026-12-02T01:00:00Z')],
        interview_data=dict(evidence={'P1': [dict(kind='patient_message', source_id='message-1',
            occurred_at=None, field_path=None, record_table=None, version=None)]}, safety_flags=[]),
        safety={}, audit=[], context=dict(consent_recording=False))
    rows = [
        ('chief_complaint', 'Patient reports cough since yesterday.', 'reported', 'clinical_fact'),
        ('pertinent_negatives', 'No blood in sputum.', 'denied', 'clinical_fact'),
        ('medications', 'Patient reports taking 5 ml last night.', 'reported', 'clinical_fact'),
        ('past_medical_history', 'Patient cannot remember remote surgery details.', 'uncertain', 'routine_gap'),
        ('medications', 'Current medicine dose unknown.', 'uncertain', 'important_gap'),
        ('history_of_present_illness', 'Breathing status is unclear.', 'uncertain', 'safety_gap'),
        ('history_of_present_illness', 'Conflicting onset dates were reported.', 'conflicting', 'routine_gap'),
    ]
    summary = BaselineClinicianSummary(patient_summary_points=['Temporary display.'],
        chief_concern='Cough', concise_narrative='Cough since yesterday.',
        physician_summary_sections=[PhysicianSummarySection(heading='Consultation context', points=['Intake.'])],
        facts=[BaselineSummaryFact(category=c, statement=t, status=s, display_role=r,
            source_turn_ids=['P1']) for c,t,s,r in rows],
        unresolved_information=[rows[3][1], rows[4][1], rows[5][1]],
        routine_information_gaps=[rows[3][1]], safety_flags=[rows[5][1]])
    return state, summary


def test_patient_and_physician_selection_preserve_complete_json_and_sources():
    state, summary = example()
    original = deepcopy(summary.model_dump())
    content = map_summary(state, summary)
    before = deepcopy(content)
    state['interview_data']['summary_display_policy'] = summary_display_policy(state, summary, content)
    apply_patient_display(state, summary)
    patient = summary.patient_facing_summary
    physician = build_physician_summary_text(content, state)
    assert 'cough since yesterday.' in patient and 'No blood in sputum.' in patient
    assert '5 ml last night' in patient and 'pulse 88 beats/min' in patient
    assert 'remote surgery details' not in patient and 'medicine dose unknown' not in patient
    assert 'Breathing status is unclear.' in patient and 'Conflicting onset dates' in patient
    assert 'remote surgery details' not in physician
    assert physician.count('Current medicine dose unknown.') == 1
    assert physician.count('Breathing status is unclear.') == 1
    assert physician.count('Conflicting onset dates were reported.') == 1
    assert physician.index('Current medicine dose unknown.') > physician.index('### Information to verify')
    assert content == before
    assert len(content['facts']) == len(original['facts'])
    assert all(f['source_refs'][0]['source_id'] == 'message-1' for f in content['facts'])
    assert summary.model_dump()['facts'] == original['facts']
    assert summary.unresolved_information == original['unresolved_information']


def test_gap_annotation_cannot_hide_reported_facts_conflicts_or_exact_safety_items():
    state, summary = example()
    summary.facts[0].display_role = 'routine_gap'  # invalid use must not hide known cough
    summary.facts[5].display_role = 'routine_gap'  # recorded safety item takes precedence
    summary.routine_information_gaps += [summary.facts[5].statement, 'Invented missing fact.']
    content = map_summary(state, summary)
    policy = summary_display_policy(state, summary, content)
    assert policy['routine_information_gaps'] == [summary.facts[3].statement]
    state['interview_data']['summary_display_policy'] = policy
    apply_patient_display(state, summary)
    for text in ['cough since yesterday.', 'Breathing status is unclear.', 'Conflicting onset dates']:
        assert text in summary.patient_facing_summary
        assert text.lower() in build_physician_summary_text(content, state).lower()


def test_fact_level_repair_uses_the_same_patient_selection_without_losing_raw_unknowns():
    state, summary = example()
    repaired, _ = repair_summary_mapping(state, summary)
    assert len(repaired.facts) == len(summary.facts)
    assert 'remote surgery details' not in repaired.patient_facing_summary
    assert 'Current medicine dose unknown.' not in repaired.patient_facing_summary
    assert 'Breathing status is unclear.' in repaired.patient_facing_summary
    assert 'Conflicting onset dates' in repaired.patient_facing_summary
    assert map_summary(state, repaired)['outstanding_questions'] == map_summary(state, summary)['outstanding_questions']


def test_unannotated_unknowns_remain_visible_and_empty_display_never_becomes_a_negative():
    state, summary = example()
    for fact in summary.facts:
        fact.display_role = 'clinical_fact'
    apply_patient_display(state, summary)
    assert 'remote surgery details' in summary.patient_facing_summary
    state['measurements'] = []
    summary.facts = [BaselineSummaryFact(category='past_medical_history', statement='Surgery details unknown.',
        status='uncertain', display_role='routine_gap', source_turn_ids=['P1'])]
    apply_patient_display(state, summary)
    assert summary.patient_summary_points == ['No symptom or history details have been established yet.']
    assert summary.facts[0].status.value == 'uncertain'


def test_short_supported_summary_does_not_need_five_patient_or_six_physician_bullets():
    summary=BaselineClinicianSummary(patient_summary_points=['You reported cough.'],
        chief_concern='Cough',concise_narrative='Cough.',
        facts=[BaselineSummaryFact(category='chief_complaint',statement='Cough.',status='reported',source_turn_ids=['P1'])],
        physician_summary_sections=[PhysicianSummarySection(heading=h,points=[t]) for h,t in [
            ('Consultation context','Intake.'),('Subjective - Chief concern','Cough.'),
            ('Subjective - History of present illness','Cough.'),('Safety and handoff','No additional statement.')]])
    session=BaselineSession(transcript=[dict(turn_id='P1',speaker='patient',text='Cough.')])
    assert not BaselineInterviewEngine._summary_quality_issues(BaselineSummaryOutput(clinician_summary=summary),session)


def test_patient_projection_keeps_case_sensitive_units_and_does_not_merge_them():
    state, summary = example()
    summary.facts = [BaselineSummaryFact(category='medications', statement=text,
        status='reported', source_turn_ids=['P1']) for text in ['mU dose reported.', 'MU dose reported.']]
    apply_patient_display(state, summary)
    assert 'mU dose reported.' in summary.patient_facing_summary
    assert 'MU dose reported.' in summary.patient_facing_summary


@pytest.mark.parametrize('state_key',['unresolved_safety_concerns','unavailable_safety_checks'])
def test_operational_safety_state_does_not_add_a_generic_patient_summary_notice(state_key):
    state, summary = example()
    summary.facts = [summary.facts[3]]  # only a routine gap, no model safety annotation
    state['measurements'] = []
    state[state_key] = {'RF006': dict(status='unknown')}
    before=deepcopy(state)
    apply_patient_display(state, summary)
    assert 'Some safety information is still unclear' not in summary.patient_facing_summary
    assert 'Information to check' not in summary.patient_facing_summary
    assert 'RF006' not in summary.patient_facing_summary
    assert 'remote surgery' not in summary.patient_facing_summary
    assert state==before  # no safety/routing/evidence state was cancelled


@pytest.mark.parametrize('text',[
    'Your family history has not been recorded.',
    'Record indicates family history was not asked; no family history data on record.',
    'Family history: not asked (no family history data on record).',
    'Surgical history was not documented.',
    'No exposure information is available.',
])
def test_empty_record_templates_are_not_patient_clinical_facts(text):
    from core.interview.summary_presentation import is_empty_record_placeholder
    assert is_empty_record_placeholder(text)
    state,summary=example()
    summary.facts.append(BaselineSummaryFact(category='family_history',statement=text,
        patient_text=text,status='record_supplied',source_turn_ids=['P1']))
    before=deepcopy(summary.facts)
    content=map_summary(state,summary);original_content=deepcopy(content)
    policy=summary_display_policy(state,summary,content)
    apply_patient_display(state,summary)
    assert text not in summary.patient_facing_summary
    assert 'Family history:' not in summary.patient_facing_summary
    assert policy['patient_placeholder_omissions'][-1]['reason']=='empty_record_metadata'
    assert content['facts'][-1]['value']==text and content['facts'][-1]['source_refs']
    assert text not in build_physician_summary_text(content,state)
    assert summary.facts==before and content==original_content


@pytest.mark.parametrize('text',[
    'No family history of cancer.',
    'No known medicine allergies.',
    'No known drug allergies recorded.',
    'No family history of cancer recorded.',
    'Father had cancer at 60.',
    'Record notes father has kidney stones; sibling details were not recorded.',
    'Your family history has not been recorded, but your father had cancer.',
    "Father's cancer diagnosis date was not recorded.",
    'Family history includes cancer but the date was not recorded.',
    'Takes Med A; dose was not recorded.',
    'Takes Med A but the dose has not been recorded.',
    'Blood pressure was not recorded; severe chest pain today.',
])
def test_known_negatives_and_mixed_substantive_facts_are_not_empty_placeholders(text):
    from core.interview.summary_presentation import is_empty_record_placeholder, record_patient_clause_text
    assert not is_empty_record_placeholder(text)
    state,summary=example()
    summary.facts=[BaselineSummaryFact(category='family_history',statement=text,
        patient_text=text,status='record_supplied',source_turn_ids=['P1'])]
    apply_patient_display(state,summary)
    assert record_patient_clause_text(text) in summary.patient_facing_summary


def test_record_placeholder_cannot_bypass_filter_by_being_mistagged_reported():
    state,summary=example()
    summary.facts=[BaselineSummaryFact(category='family_history',
        statement='Family history has not been recorded.',status='reported',source_turn_ids=['P1'])]
    apply_patient_display(state,summary)
    assert 'Family history' not in summary.patient_facing_summary
    assert summary.facts[0].status.value=='reported'  # projection, not clinical reclassification


def test_specific_safety_gap_is_not_hidden_as_routine_record_metadata():
    state,summary=example()
    summary.facts=[BaselineSummaryFact(category='ob_history',
        statement='Pregnancy status has not been recorded.',
        patient_text='Your pregnancy status is still unclear.',
        status='uncertain',display_role='safety_gap',source_turn_ids=['P1'])]
    before=deepcopy(summary.facts)
    apply_patient_display(state,summary)
    assert 'Your pregnancy status is still unclear.' in summary.patient_facing_summary
    assert summary.facts==before


def test_specific_safety_uncertainty_and_conflicts_remain_visible():
    state,summary=example()
    before=deepcopy(summary.facts)
    summary.facts[5].patient_text='Some safety information is still unclear and has been recorded for the clinician.'
    apply_patient_display(state,summary)
    assert 'Breathing status is unclear.' in summary.patient_facing_summary
    assert 'Conflicting onset dates' in summary.patient_facing_summary
    assert 'Some safety information' not in summary.patient_facing_summary
    assert summary.facts[5].statement==before[5].statement


def test_model_generic_patient_group_cannot_replace_specific_safety_facts():
    from core.interview.baseline_interview import SummaryDisplayGroup
    state,summary=example()
    fact=summary.facts[5];fact.display_id='F1'
    summary.facts=[fact]
    summary.display_groups=[SummaryDisplayGroup(audience='patient',
        category=fact.category,fact_keys=['F1'],
        text='Some safety information is still unclear and has been recorded for the clinician.')]
    apply_patient_display(state,summary)
    assert 'Breathing status is unclear.' in summary.patient_facing_summary
    assert 'Some safety information' not in summary.patient_facing_summary


@pytest.mark.parametrize('text,expected',[
    ('Your record lists you as a nonsmoker.','You are a nonsmoker.'),
    ('The record lists you as a former smoker.','You are a former smoker.'),
    ('Record lists you as not taking medication.','You are not taking medication.'),
    ('Your record lists your father as diabetic.','Your record lists your father as diabetic.'),
    ('Your record from 2024 lists you as a nonsmoker.','Your record from 2024 lists you as a nonsmoker.'),
])
def test_record_list_wrapper_handles_copula_but_retains_qualified_or_family_attribution(text,expected):
    from core.interview.summary_presentation import record_patient_clause_text
    assert record_patient_clause_text(text)==expected


@pytest.mark.parametrize('reviewed',[False,True])
def test_record_patient_projection_has_one_attribution_without_rewriting_evidence(reviewed):
    from core.interview.baseline_interview import SummaryDisplayGroup
    state,summary=example()
    text='Your record notes you do not smoke, enjoy walking around your neighborhood, and have construction-dust exposure.'
    summary.facts=[BaselineSummaryFact(category='social_exposure_diet',
        statement='Record documents nonsmoker, neighborhood walking and construction-dust exposure.',
        patient_text=text,status='record_supplied',source_turn_ids=['P1'],display_id='F1')]
    summary.display_groups=[SummaryDisplayGroup(audience='patient',category='social_exposure_diet',
        fact_keys=['F1'],text=text)]
    if reviewed:
        state['interview_data']['summary_fact_review']={'status':'verified'}
    original_facts=deepcopy(summary.facts)
    content=map_summary(state,summary);original_content=deepcopy(content)
    state['interview_data']['summary_display_policy']=summary_display_policy(state,summary,content)
    physician=build_physician_summary_text(content,state)
    apply_patient_display(state,summary)
    patient=summary.patient_facing_summary
    assert 'Your existing record notes: You do not smoke, enjoy walking around your neighborhood, and have construction-dust exposure.' in patient
    assert patient.count('Your existing record notes:')==1
    assert 'Your record notes you' not in patient
    assert summary.facts==original_facts and content==original_content
    assert build_physician_summary_text(content,state)==physician


@pytest.mark.parametrize('reviewed',[False,True])
def test_empty_record_paraphrase_falls_back_to_the_known_fact(reviewed):
    from core.interview.baseline_interview import SummaryDisplayGroup
    state,summary=example()
    summary.facts=[BaselineSummaryFact(category='allergies',statement='No known medicine allergies.',
        patient_text='Your record notes:',status='record_supplied',source_turn_ids=['P1'],display_id='F1')]
    summary.display_groups=[SummaryDisplayGroup(audience='patient',category='allergies',
        fact_keys=['F1'],text='No known medicine allergies.')]
    if reviewed:
        state['interview_data']['summary_fact_review']={'status':'verified'}
    apply_patient_display(state,summary)
    assert 'Your existing record notes: No known medicine allergies.' in summary.patient_facing_summary


def test_plain_patient_wording_does_not_replace_the_professional_fact_or_its_source():
    state, summary = example()
    summary.facts[0].patient_text = 'Your cough started yesterday.'
    before = deepcopy(summary.facts[0].model_dump())
    apply_patient_display(state, summary)
    assert 'Your cough started yesterday.' in summary.patient_facing_summary
    assert 'Patient reports cough since yesterday.' not in summary.patient_facing_summary
    assert summary.facts[0].model_dump() == before


def test_material_domain_gaps_cannot_be_hidden_from_physician_as_routine_background():
    state, summary = example()
    for category,text in [('history_of_present_illness','Current symptom severity unknown.'),
                          ('medications','Medication dose unknown.'),('allergies','Drug allergy status unknown.')]:
        summary.facts.append(BaselineSummaryFact(category=category,statement=text,status='uncertain',
            source_turn_ids=['P1'],display_role='routine_gap'))
        summary.unresolved_information.append(text)
        summary.routine_information_gaps.append(text)
    content=map_summary(state,summary)
    policy=summary_display_policy(state,summary,content)
    state['interview_data']['summary_display_policy']=policy
    text=build_physician_summary_text(content,state)
    for phrase in ['Current symptom severity unknown.','Medication dose unknown.','Drug allergy status unknown.']:
        assert phrase in text
        assert phrase not in policy['routine_information_gaps']
    assert len(policy['role_overrides'])==3
    assert 'remote surgery details' not in text


def test_exact_unchanged_fact_survives_an_invalid_replacement_link_without_replacing_history():
    state,summary=example()
    summary.facts=summary.facts[:1]
    old_content=map_summary(state,summary)
    state['summary_history']=[dict(content=old_content)]
    old_id=old_content['facts'][0]['fact_id']
    summary.facts[0].supersedes_fact_id=old_id  # P1 is not a correction
    repaired,actions=repair_summary_mapping(state,summary)
    assert len(repaired.facts)==1 and repaired.facts[0].supersedes_fact_id is None
    assert any(a['action']=='unchanged_fact_replacement_link_removed' for a in actions)
    mapped=map_summary(state,repaired)
    assert len(mapped['facts'])==1 and mapped['facts'][0]['fact_id']==old_id


def test_replacement_quality_check_rejects_metadata_without_real_correction_evidence():
    state,summary=example()
    summary.facts=summary.facts[:1]
    summary.facts[0].supersedes_fact_id='previous'
    session=BaselineSession(transcript=[dict(turn_id='P1',speaker='patient',text='Cough.')],
        patient_context=dict(previous_api_facts=[dict(fact_id='previous',field_path='subjective.chief_complaint')]))
    issues=BaselineInterviewEngine._summary_quality_issues(BaselineSummaryOutput(clinician_summary=summary),session)
    assert any(issue.startswith('replacement:') for issue in issues)
    session.transcript.append(dict(turn_id='C1',speaker='patient',text='Correction.'))
    summary.facts[0].source_turn_ids=['C1']
    issues=BaselineInterviewEngine._summary_quality_issues(BaselineSummaryOutput(clinician_summary=summary),session)
    assert not any(issue.startswith('replacement:') for issue in issues)


def test_summary_generation_never_sends_prior_summary_or_prior_fact_values_to_model():
    from core.interview.config import Settings
    class Capture:
        def __init__(self): self.payload=None
        def generate_structured(self, **kwargs):
            import json
            self.payload=json.loads(kwargs['user_prompt'])
            return BaselineSummaryOutput(clinician_summary=BaselineClinicianSummary(
                patient_summary_points=['You reported cough.'],chief_concern='Cough',concise_narrative='Cough.',
                facts=[BaselineSummaryFact(category='chief_complaint',statement='Cough.',status='reported',source_turn_ids=['P1'])],
                physician_summary_sections=[PhysicianSummarySection(heading=h,points=['Cough.']) for h in [
                    'Consultation context','Subjective - Chief concern','Subjective - History of present illness','Safety and handoff']]))
    state,prior=example()
    prior.chief_concern='PRIOR_SUMMARY_SENTINEL'
    session=BaselineSession(current_summary=prior,
        patient_context=dict(age=30,previous_api_facts=[dict(fact_id='old',value='PRIOR_FACT_SENTINEL')]),
        transcript=[dict(turn_id='P1',speaker='patient',text='Cough.'),
                    dict(turn_id='C1',speaker='patient',text='Also a new concern.')])
    capture=Capture()
    engine=BaselineInterviewEngine(capture,Settings(_env_file=None))
    engine.summarize(session)
    import json
    payload=json.dumps(capture.payload)
    assert 'PRIOR_SUMMARY_SENTINEL' not in payload and 'PRIOR_FACT_SENTINEL' not in payload
    assert 'current_summary' not in capture.payload
    assert 'previous_api_facts' not in capture.payload['patient_context']
    assert 'collected_information_ledger' not in capture.payload
    assert capture.payload['patient_context']['age']==30
    assert capture.payload['transcript']==session.transcript
    assert session.current_summary.chief_concern=='PRIOR_SUMMARY_SENTINEL'


def test_correction_link_is_resolved_after_generation_using_unique_original_source():
    state,summary=example()
    summary.facts=[BaselineSummaryFact(category='history_of_present_illness',statement='Three days.',
        status='reported',source_turn_ids=['P1'])]
    old=map_summary(state,summary)
    state['summary_history']=[dict(content=old)]
    state['interview_data']['evidence']['C1']=[dict(kind='patient_correction',source_id='correction-1',
        occurred_at=None,field_path=None,record_table=None,version=None)]
    summary.facts=[BaselineSummaryFact(category='history_of_present_illness',statement='Five days.',
        status='reported',source_turn_ids=['C1'],corrects_source_turn_ids=['P1'])]
    result=map_summary(state,summary)
    current=next(f for f in result['facts'] if f['value']=='Five days.')
    assert current['supersedes_fact_id']==old['facts'][0]['fact_id']
    assert summary.facts[0].supersedes_fact_id is None
