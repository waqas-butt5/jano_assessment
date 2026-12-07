"""Audience headings, clinical synthesis and source-linked registration corrections."""
from copy import deepcopy

import pytest

from core.app.patient_messages import summary_review_text, SUMMARY_CHECK_REQUEST
from core.app.physician_summary import enrich_physician_package, build_physician_summary_text
from core.app.summary_mapping import (apply_patient_display, map_summary,
    semantic_display_groups, summary_display_policy)
from core.app.summary_profile import profile_corrections
from core.interview.baseline_interview import BaselineSummaryFact, SummaryDisplayGroup
from core.interview.measurement_display import replace_measurement_points
from core.interview.summary_presentation import without_closing_filler
from test_semantic_summary_groups import example
from test_api import setup


def test_acquisition_source_ids_are_hidden_only_when_explicitly_labelled():
    from core.interview.baseline_interview import BaselineInterviewEngine
    raw='Capture not completed (system record U2: not completed).'
    clean=BaselineInterviewEngine._strip_visible_source_ids(raw)
    assert 'U2' not in clean and 'not completed' in clean
    assert BaselineInterviewEngine._strip_visible_source_ids('U2 is a named laboratory marker.')=='U2 is a named laboratory marker.'


@pytest.mark.parametrize('text', [
    'You had nothing else to add.', 'Patient states there is nothing else she would like the clinician to know about today.',
    'You said you have nothing more to add.', 'Nothing else to add.',
])
def test_conversational_closing_is_not_a_displayed_clinical_fact(text):
    assert without_closing_filler(text) == ''
    state, summary = example()
    summary.facts.append(BaselineSummaryFact(category='history_of_present_illness',
        statement=text, patient_text=text, source_turn_ids=['P1'], status='reported'))
    before = deepcopy(summary.facts)
    content = map_summary(state,summary)
    apply_patient_display(state,summary)
    assert 'nothing' not in summary.patient_facing_summary.lower()
    doctor = build_physician_summary_text(content,state)
    assert 'nothing' not in doctor.lower()
    assert summary.facts == before and content['facts'][-1]['value'] == text


@pytest.mark.parametrize('text', [
    'No other symptoms.', 'No chest pain or difficulty breathing.', 'No other medications.',
    'Nothing makes the pain better.', 'You had nothing else to add, but now you have chest pain.',
])
def test_clinical_negatives_qualifiers_and_mixed_clauses_are_not_removed(text):
    assert without_closing_filler(text) == text


def test_mixed_paragraph_retains_all_clinical_sentences():
    text = 'Dysuria since yesterday. There is nothing else she would like the clinician to know about today. No fever.'
    assert without_closing_filler(text) == 'Dysuria since yesterday. No fever.'


def test_patient_topics_are_single_headings_with_separate_bullets_and_no_lost_facts():
    state, summary = example()
    summary.facts += [BaselineSummaryFact(category=category, statement=text,
        patient_text=text, status='reported', source_turn_ids=['P1']) for category,text in [
        ('medications', 'You take Trust pills.'), ('allergies', 'Shrimp once caused a rash.'),
        ('ob_history', 'Your last period started October 20.')]]
    before = deepcopy(summary.facts)
    state['measurements'] = [dict(metric='heart_rate', value=88, unit='beats/min')]
    apply_patient_display(state, summary)
    text = summary_review_text(summary.patient_facing_summary)
    for heading in ['Symptoms:', 'Medications:', 'Allergies:', 'Menstrual and pregnancy history:', 'Measurements:']:
        assert text.count(heading) == 1
        assert heading + '\n\n- ' in text
    assert '5 kg over 2 months' in text and 'Trust pills' in text and 'Shrimp' in text
    assert text.count('racing heart') == 1
    assert text.endswith('\n\n' + SUMMARY_CHECK_REQUEST)
    assert summary_review_text(text) == text
    assert summary.facts == before
    assert 'Medical history:' not in text  # no empty headings


def test_measurement_replacement_keeps_the_heading_and_repeat_history():
    points = ['Symptoms: You have a cough.', 'Measurements: Your recorded measurements were: pulse 88 beats/min.']
    result, replaced = replace_measurement_points(points, 'pulse: initial 88 beats/min, repeat 86 beats/min')
    assert replaced and result[0] == points[0]
    assert result[1].startswith('Measurements: Your recorded measurements were: ')
    assert 'initial 88' in result[1] and 'repeat 86' in result[1]


def test_physician_rejects_cross_category_hpi_and_preserves_separate_negatives():
    state, summary = example()
    rows = [('chief_complaint', 'Painful urination.', 'reported'),
            ('history_of_present_illness', 'Started yesterday; unchanged.', 'reported'),
            ('pertinent_negatives', 'No visible blood in urine.', 'denied'),
            ('history_of_present_illness', 'Worse during urination; no treatment tried.', 'reported')]
    summary.facts = [BaselineSummaryFact(category=c, statement=t, status=s,
        display_id='F'+str(i), source_turn_ids=['P1']) for i,(c,t,s) in enumerate(rows)]
    summary.display_groups = [SummaryDisplayGroup(audience='physician', category='history_of_present_illness',
        fact_keys=['F0','F1','F2','F3'], text='Dysuria since yesterday, unchanged, aggravated by voiding; no visible hematuria or treatment tried.')]
    content = map_summary(state, summary)
    before = deepcopy(content)
    policy = summary_display_policy(state, summary, content)
    assert policy['semantic_grouping']['physician']['rejected_groups'][0]['reason']=='category_mismatch'
    state['interview_data']['summary_display_policy'] = policy
    text = build_physician_summary_text(content, state)
    assert 'Chief complaint: Dysuria.' in text
    assert 'History of present illness: Started yesterday; unchanged.' in text
    assert 'Pertinent negatives: No visible blood in urine.' in text
    assert 'Worse during urination; no treatment tried.' in text
    assert 'Painful urination.' not in text and content == before


def test_physician_fallback_uses_symptom_terms_without_creating_a_diagnosis():
    state, summary = example()
    summary.display_groups = []
    summary.facts = [BaselineSummaryFact(category='history_of_present_illness',
        statement='Patient reports a racing heart but no painful urination.', status='reported', source_turn_ids=['P1'])]
    content = map_summary(state, summary)
    text = build_physician_summary_text(content, state)
    assert 'palpitations but no dysuria' in text
    assert 'tachycardia' not in text and 'infection' not in text
    assert content['facts'][0]['value'] == summary.facts[0].statement


def test_clinical_synonym_normalization_does_not_echo_the_same_term():
    from core.app.physician_summary import _clean_statement
    assert _clean_statement('Dysuria (painful urination).',{})=='Dysuria.'
    assert _clean_statement('Palpitations (racing heart).',{})=='Palpitations.'


def test_unrelated_categories_cannot_be_hidden_in_one_clinical_group():
    state, summary = example()
    summary.facts[3].category = 'medications'
    summary.display_groups = [SummaryDisplayGroup(audience='physician', category='chief_complaint',
        fact_keys=['F0','F3'], text='Intermittent palpitations with loss of 5 kg over 2 months.')]
    groups, audit = semantic_display_groups(summary, 'physician')
    assert not groups and audit['rejected_groups'][0]['reason'] == 'category_mismatch'
    assert audit['fallback_fact_indices'] == [0,1,2,3]


def test_reviewed_prose_cannot_add_a_new_anatomical_qualifier():
    state,summary=example()
    summary.facts=[BaselineSummaryFact(category='pertinent_negatives',display_id=key,
        statement=text,status='denied',source_turn_ids=['P1'])
        for key,text in [('F1','No nausea.'),('F2','No discharge.')]]
    summary.display_groups=[SummaryDisplayGroup(audience='physician',category='pertinent_negatives',
        fact_keys=['F1','F2'],text='No nausea or vaginal discharge.')]
    groups,audit=semantic_display_groups(summary,'physician',strict_vocabulary=True)
    assert not groups and audit['rejected_groups'][0]['reason']=='new_content_vocabulary'
    assert audit['fallback_fact_indices']==[0,1]
    summary.display_groups[0].text='No nausea or discharge.'
    groups,audit=semantic_display_groups(summary,'physician',strict_vocabulary=True)
    assert groups and not audit['fallback_fact_indices']


def test_legacy_hpi_mapping_cannot_swallow_negatives_or_medications():
    state,summary=example()
    summary.facts=[BaselineSummaryFact(category=category,statement=text,patient_text=text,
        status=status,source_turn_ids=['P1'],display_id='F'+str(i),
        history_element='intervention' if category=='medications' else None)
        for i,(category,text,status) in enumerate([
            ('chief_complaint','Dysuria.','reported'),
            ('history_of_present_illness','Started yesterday; unchanged.','reported'),
            ('pertinent_negatives','No fever or hematuria.','denied'),
            ('medications','Med A 5 mg taken today.','reported')])]
    summary.display_groups=[]
    content=map_summary(state,summary);before=deepcopy(content)
    ids=[f['fact_id'] for f in content['facts']]
    state['interview_data']['summary_display_policy']={
        'physician_display_groups':[dict(category='history_of_present_illness',text='Legacy merged prose.',fact_ids=ids)],
        'narrative_fact_ids':ids}
    text=build_physician_summary_text(content,state)
    hpi=next(line for line in text.splitlines() if line.startswith('- History of present illness:'))
    assert hpi=='- History of present illness: Started yesterday; unchanged.'
    assert '- Chief complaint: Dysuria.' in text
    assert '- Pertinent negatives: No fever or hematuria.' in text
    assert '- Medications: Med A 5 mg taken today.' in text
    assert 'Legacy merged prose' not in text and content==before


@pytest.mark.parametrize('field,old,new,category,statement,key', [
    ('age',28,'30','past_medical_history','Your age is 30, correcting registration.','age'),
    ('sex','M','F','past_medical_history','Your registered sex should be female.','gender'),
    ('pregnancy_status','not_pregnant','pregnant','ob_history','You clarified that you are pregnant.','pregnancy_status'),
])
def test_registration_correction_updates_both_displays_not_backend_context(field,old,new,category,statement,key):
    state, summary = example()
    state['context']['patient'] = {'age':28, 'sex':'M', 'pregnancy_status':'not_pregnant'}
    state['context']['patient'][field] = old
    state['interview_data']['evidence']['C1'] = [dict(kind='patient_correction',source_id='correction-1',
        occurred_at=None, field_path=None, record_table=None, version=None)]
    summary.facts = [BaselineSummaryFact(category=category, statement=statement, patient_text=statement,
        status='reported', source_turn_ids=['C1'], corrects_profile_field=field, corrected_profile_value=new,display_id='F1')]
    summary.display_groups = []
    before = deepcopy(state['context'])
    state['interview_data']['summary_fact_review']={'status':'verified','profile_only_fact_keys':['F1']}
    content = map_summary(state, summary)
    state['interview_data']['summary_display_policy'] = summary_display_policy(state, summary, content)
    apply_patient_display(state, summary)
    enriched = enrich_physician_package(state, content)
    assert statement in summary.patient_facing_summary
    assert enriched['patient_profile'][key] == (int(new) if field == 'age' else new)
    assert 'Registration details corrected by patient: ' + field.replace('_',' ') in enriched['physician_summary']
    assert state['context'] == before
    assert content['facts'][0]['source_refs'][0]['kind'] == 'patient_correction'
    assert state['interview_data']['summary_display_policy']['profile_corrections'][0]['source_turn_ids'] == ['C1']
    assert statement not in enriched['physician_summary']  # already represented in the corrected profile


@pytest.mark.parametrize('status,turn,value', [('uncertain','C1','pregnant'),
    ('reported','R1','pregnant'), ('reported','P404','pregnant'), ('reported','C1','maybe')])
def test_uncertain_record_only_missing_source_or_invalid_correction_cannot_override_profile(status,turn,value):
    state,summary = example()
    state['interview_data']['evidence'].update(C1=[dict(kind='patient_correction')], R1=[dict(kind='record')])
    summary.facts = [BaselineSummaryFact(category='ob_history',statement='Pregnancy detail.',status=status,
        source_turn_ids=[turn],corrects_profile_field='pregnancy_status',corrected_profile_value=value)]
    accepted, rejected = profile_corrections(state,summary)
    assert not accepted and rejected


def test_legacy_mixed_profile_fact_is_not_deleted_with_its_clinical_history():
    state,summary=example()
    state['interview_data']['evidence']['C1']=[dict(kind='patient_correction')]
    summary.facts=[BaselineSummaryFact(category='ob_history',display_id='F1',status='reported',
        source_turn_ids=['C1'],statement='LMP around May; no recent period. Reports not pregnant.',
        patient_text='Your last period was around May; no recent period. You report not being pregnant.',
        corrects_profile_field='pregnancy_status',corrected_profile_value='not_pregnant')]
    summary.display_groups=[]
    content=map_summary(state,summary)
    state['interview_data']['summary_display_policy']=summary_display_policy(state,summary,content)
    before=deepcopy(content)
    text=build_physician_summary_text(content,state)
    assert 'Obstetric and gynecologic history:' in text
    assert 'LMP around May; no recent period.' in text
    assert state['interview_data']['summary_display_policy']['profile_only_fact_ids']==[]
    assert content==before


def test_newest_source_wins_not_fact_list_order_and_equal_rank_conflicts_do_not_guess():
    state, summary = example()
    state['interview_data']['evidence'].update(C1=[dict(kind='patient_correction')], C2=[dict(kind='patient_correction')])
    summary.facts = [BaselineSummaryFact(category='past_medical_history',statement='Corrected age '+age,
        status='reported', source_turn_ids=[turn],corrects_profile_field='age',corrected_profile_value=age)
        for age,turn in [('31','C2'),('30','C1')]]
    accepted, rejected = profile_corrections(state,summary)
    assert accepted[0]['value'] == 31 and not rejected
    summary.facts[1].source_turn_ids = ['C2']
    accepted, rejected = profile_corrections(state,summary)
    assert not accepted and rejected[0]['reason'] == 'conflicting_profile_corrections'


def test_api_correction_revision_persists_corrected_registration_and_sources(setup, monkeypatch):
    import test_interview_engine as transport
    from core.app.worker import run_once
    from test_api import start, post, message, confirmation
    client, service, received, _ = setup
    original_context = service.backend.context
    def background(consultation_id):
        value = original_context(consultation_id)
        value['patient']['age'] = 28
        return value
    service.backend.context = background
    original_builder = transport.summary_output
    def corrected_output(payload):
        output = original_builder(payload)
        turns = [turn for turn in payload['transcript'] if turn['turn_id'].startswith('C')]
        if turns:
            output.clinician_summary.facts.append(BaselineSummaryFact(category='past_medical_history',
                statement='Patient corrected registered age to 30.', patient_text='Your age is 30, not 28.',
                source_turn_ids=[turns[-1]['turn_id']], status='reported',
                corrects_profile_field='age', corrected_profile_value='30'))
        return output
    monkeypatch.setattr(transport, 'summary_output', corrected_output)
    service.engine, _ = transport.engine([transport.SUMMARY])
    path, opening = start(client)
    assert post(client,path+'/messages',message('Cough for three days.',opening['question_id'])).json()['action'] == 'generate_summary'
    run_once(service)
    with service.store.read() as db:
        state = service.store.load(db,path.split('/')[-1])
    preview = state['summary_history'][-1]
    body = confirmation(preview,'request_changes')
    body['text'] = 'The symptoms lasted five days. My age is 30, not 28 as registered.'
    assert post(client,path+'/summary-confirmations',body).status_code == 202
    run_once(service)
    with service.store.read() as db:
        state = service.store.load(db,path.split('/')[-1])
    revised = state['summary_history'][-1]
    assert revised['summary_version'] == 2
    assert 'Patient information:' in revised['patient_confirmation_text']
    assert 'Your age is 30, not 28.' in revised['patient_confirmation_text']
    assert state['context']['patient']['age'] == 28
    assert post(client,path+'/summary-confirmations',confirmation(revised)).status_code == 202
    physician = client.get(path+'/physician_summary').json()
    assert 'Age: 30 years' in physician['physician_summary_text']
    assert 'Age: 28 years' not in physician['physician_summary_text']
    fact = next(f for f in physician['content']['facts'] if f['value']=='Patient corrected registered age to 30.')
    assert fact['source_refs'][0]['kind'] == 'patient_correction'
