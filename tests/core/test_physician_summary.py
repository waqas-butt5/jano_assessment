from copy import deepcopy
import pytest

from core.app.physician_summary import enrich_physician_package, build_physician_summary_text, HISTORY_SECTIONS
from core.app.contract import validate
from core.app.worker import run_once
from test_api import assert_idempotent_reply, setup, start, post, message, confirmation


def test_readable_package_retains_supported_domains_and_excludes_identity_and_hidden_guesses():
    state = dict(status='summary_generating', context=dict(
        patient=dict(age=26, sex='F', name='Private Person', date_of_birth='2000-03-04', pregnancy_status='prefer_not_to_say'),
        todays_visit=dict(visit_type='follow_up'), availability=dict(conditions='available', lab_results='available'),
        conditions=[dict(condition_id='condition-1', name='Documented asthma', recorded_at='2025-01-01')],
        lab_results=[dict(lab_result_id='lab-1', test_name='Recorded test', value=12, unit='mg/dL', result_date='2026-11-29')]),
        interview_data=dict(coverage_state={}, transcript=[]),
        internal_differential=dict(candidates=[dict(condition_name='Hidden guess must not appear')]))
    content = dict(subjective=dict(
        chief_complaint=[dict(text='Private Person reports cough.', fact_ids=['f1'])],
        history_of_present_illness=[dict(text='Cough began yesterday (P1).', fact_ids=['f1']), dict(text='Symptoms occur at night.',fact_ids=['f2'])],
        pertinent_negatives=[dict(text='No reported chest pain.',fact_ids=['f3'])],
        past_medical_history=[], social_exposure_diet=[dict(text='Nonsmoker.',fact_ids=['f4'])],
        family_history=[dict(text='Father has hypertension.',fact_ids=['f5'])],
        medications=[dict(text='Reports an inhaler.',fact_ids=['f6'])],
        allergies=[dict(text='No known drug allergy.',fact_ids=['f7'])],
        ob_history=[dict(text='LMP reportedly 20 October.',fact_ids=['f8'])]),
        objective=[dict(metric='heart_rate',value=112.0,unit='beats/min',measured_at='2026-11-30T01:00:00Z',source='device',device_id='oximeter'),
                   dict(metric='heart_rate',value=110.0,unit='beats/min',measured_at='2026-11-30T01:05:00Z',source='device',device_id='oximeter',repeat_of_measurement_id='old-reading')],
        facts=[], safety_handoff=dict(level='L2',rationale='Recorded concern'),
        outstanding_questions=['Dose not confirmed.'],question_answer_audit=[])
    content['facts']=[dict(fact_id='lab-fact',field_path='objective',value='Recorded test: 12 mg/dL.',
        status='documented',supersedes_fact_id=None,source_refs=[dict(kind='record',
            record_table='lab_results',source_id='lab-1',occurred_at='2026-11-29')])]
    state['interview_data']['summary_display_policy']=dict(current_summary_fact_ids=['lab-fact'])
    original = deepcopy(content)
    enriched = enrich_physician_package(state,content)
    text = enriched['physician_summary']
    assert 'Age: 26 years' in text and 'Sex: female' in text
    assert 'Cough began yesterday. Symptoms occur at night.' in text
    assert '- History of present illness:' in text and '- Chief complaint:' in text
    assert '- Pertinent negatives:' in text and '- Medications:' in text
    for word in ['No reported chest pain','Nonsmoker','Father has hypertension','Reports an inhaler','No known drug allergy','20 October','2026-11-29','Recorded test','Dose not confirmed']:
        assert word in text
    assert 'pulse: initial 112 beats/min, repeat 110 beats/min' in text
    assert 'Recorded acquisition dates: 2026-11-30' in text
    assert '2026-11-30T01:05:00Z' not in text and 'source device' not in text
    assert enriched['objective'][1]['measured_at'] == '2026-11-30T01:05:00Z'
    assert enriched['objective'][1]['source'] == 'device'
    assert all(word not in text for word in ['Private Person','2000-03-04','Hidden guess','P1'])
    assert 'name' not in enriched['patient_profile'] and 'date_of_birth' not in enriched['patient_profile']
    assert all(enriched[key] == value for key,value in original.items())


def test_four_section_layout_preserves_content_and_keeps_each_category_on_its_own_line():
    content = dict(subjective={key: [dict(text=label+' fact.', fact_ids=[])] for key,label in HISTORY_SECTIONS},
                   objective=[dict(metric='temperature_c',value=36.7,unit='°C',
                                   measured_at='2026-12-01T03:00:00Z',source='manual')],
                   facts=[], safety_handoff=dict(level=None, requires_immediate_action=False),
                   outstanding_questions=['First missing detail.', 'Second missing detail.'])
    original = deepcopy(content)
    state = dict(context=dict(patient=dict(age=26,sex='F'),todays_visit=dict(visit_type='first')),
                 interview_data={})
    text = build_physician_summary_text(content,state)
    assert content == original
    assert [line for line in text.splitlines() if line.startswith('## ')] == [
        '## Patient profile', '## Subjective', '## Objective', '## Safety and handoff metadata']
    assert '\n- Age: 26 years\n- Sex: female\n' in text
    for _,label in HISTORY_SECTIONS:
        assert label+' fact.' in text
        assert '\n- '+label+':' in text
    assert '### Relevant existing records' not in text  # no empty record boilerplate
    assert '\n- temperature 36.7 °C' in text
    assert '\n- First missing detail.\n- Second missing detail.' in text
    assert '\n- Immediate action required: false.' in text
    assert 'Patient confirmation:' not in text


def record_layout_example():
    stamp='2026-12-01T13:10:10.896957+00:00'
    rows=[
        ('family_history','Record indicates family history was not asked; no family history data on record.','documented'),
        ('past_medical_history','Bronchial asthma recorded at the previous visit.','documented'),
        ('family_history','No family history of cancer.','documented'),
        ('family_history','Father has kidney stones; sibling details were not recorded.','documented'),
        ('medications','Medication strength has not been recorded.','unknown'),
        ('objective','Previous auscultation documented wheeze.','documented'),
    ]
    facts=[];subjective={}
    for i,(category,text,status) in enumerate(rows):
        fid='F'+str(i)
        facts.append(dict(fact_id=fid,field_path='objective' if category=='objective' else 'subjective.'+category,value=text,status=status,
            source_refs=[dict(kind='record',record_table='documents',source_id='doc-'+str(i),
                              occurred_at=stamp,version='1',field_path=None)],supersedes_fact_id=None))
        if category!='objective':
            subjective.setdefault(category,[]).append(dict(text=text,fact_ids=[fid]))
    state=dict(context=dict(patient=dict(age=34,sex='M',pregnancy_status='not_applicable'),
        todays_visit=dict(visit_type='returning'),availability={}),
        interview_data=dict(summary_display_policy=dict(current_summary_fact_ids=[fact['fact_id'] for fact in facts])))
    content=dict(subjective=subjective,facts=facts,objective=[],
        safety_handoff=dict(level='L2',requires_immediate_action=False,rationale='Recorded concern.'),
        outstanding_questions=[rows[0][1]])
    return state,content,stamp


def test_existing_records_follow_safety_precede_verification_and_show_date_only():
    state,content,stamp=record_layout_example()
    before=deepcopy(content);before_state=deepcopy(state)
    enriched=enrich_physician_package(state,content)
    text=enriched['physician_summary']
    assert text.index('## Safety and handoff metadata') < text.index('### Relevant existing records') < text.index('### Information to verify')
    assert '[record date 2026-12-01].' in text
    assert stamp not in text and '13:10:10' not in text
    assert before['facts'][0]['value'] not in text  # no placeholder in either duplicate location
    assert 'No family history of cancer.' in text
    assert 'Father has kidney stones; sibling details were not recorded.' in text
    assert 'Medication strength has not been recorded.' in text
    assert text.index('Medication strength has not been recorded.') > text.index('### Information to verify')
    records_text=text.split('### Relevant existing records')[1].split('### Information to verify')[0]
    assert 'Previous auscultation documented wheeze [record date 2026-12-01].' in records_text
    assert 'Bronchial asthma' not in records_text and 'Father has kidney stones' not in records_text
    assert 'documented history:' not in text
    assert len(enriched['patient_profile']['records'])==6  # raw structured record list remains complete
    assert all(record['recorded_at']==stamp for record in enriched['patient_profile']['records'])
    assert all(enriched[key]==value for key,value in before.items())
    assert state==before_state


def test_only_empty_documented_history_does_not_create_a_records_heading():
    state,content,_=record_layout_example()
    content['facts']=content['facts'][:1]
    content['subjective']={'family_history':content['subjective']['family_history'][:1]}
    text=build_physician_summary_text(content,state)
    assert '### Relevant existing records' not in text
    assert 'Record indicates family history was not asked' not in text
    assert 'Family history:' not in text
    assert content['facts'][0]['value'].startswith('Record indicates')


def test_records_require_current_selection_not_backend_availability_or_old_fact_history():
    state,content,_=record_layout_example()
    state['context'].update(availability=dict(conditions='available'),
        conditions=[dict(condition_id='unrelated',name='Resolved unrelated condition')])
    state['interview_data']['summary_display_policy']['current_summary_fact_ids']=['F1']
    before=deepcopy(content);before_state=deepcopy(state)
    text=build_physician_summary_text(content,state)
    assert '### Relevant existing records' not in text
    assert 'Resolved unrelated condition' not in text
    assert 'Previous auscultation' not in text  # retained fact history, not currently selected
    assert 'Bronchial asthma' in text
    assert content==before and state==before_state


def test_shared_document_id_does_not_hide_a_distinct_selected_record_fact():
    state,content,_=record_layout_example()
    for fact in content['facts']:
        fact['source_refs'][0]['source_id']='same-document'
    text=build_physician_summary_text(content,state)
    block=text.split('### Relevant existing records')[1].split('### Information to verify')[0]
    assert 'Previous auscultation documented wheeze' in block
    assert 'Bronchial asthma' not in block
    assert 'Medication strength' not in block
    assert 'documented history:' not in block


def test_no_record_dump_for_legacy_package_without_current_fact_selection():
    state,content,_=record_layout_example()
    state['interview_data'].pop('summary_display_policy')
    assert '### Relevant existing records' not in build_physician_summary_text(content,state)
    assert len(content['facts'])==6


def test_current_acquisition_status_is_objective_workflow_not_historical_finding():
    state,content,_=record_layout_example()
    state['consultation_id']='current-consultation'
    state['interview_data']['transcript']=[dict(turn_id='U2',speaker='system',
        text='Measurement not_completed: No usable recording.')]
    content['facts'].append(dict(fact_id='capture-status',field_path='objective',
        value='Lung-sound recording not completed (U2).',status='documented',
        supersedes_fact_id=None,source_refs=[dict(kind='record',record_table='consultations',
            source_id=state['consultation_id'],field_path='interview_data.transcript[0].text',
            occurred_at=None,version=None)]))
    state['interview_data']['summary_display_policy']['current_summary_fact_ids'].append('capture-status')
    before=deepcopy(content)
    text=build_physician_summary_text(content,state)
    objective=text.split('## Objective')[1].split('## Safety and handoff metadata')[0]
    records=text.split('### Relevant existing records')[1].split('### Information to verify')[0]
    assert 'Acquisition status: Lung-sound recording not completed.' in objective
    assert 'U2' not in objective and 'U2' in content['facts'][-1]['value']
    assert 'Lung-sound recording' not in records
    assert 'Previous auscultation' in records
    assert content==before and content['objective']==[]


def test_record_dates_preserve_distinct_events_and_no_documented_history_prefix():
    state,content,_=record_layout_example()
    original=content['facts'][-1]
    original['value']='documented history: Previous auscultation documented wheeze.'
    other=deepcopy(original)
    other.update(fact_id='F6')
    other['source_refs'][0].update(source_id='another-visit',occurred_at='2026-11-20T04:00:00Z')
    content['facts'].append(other)
    state['interview_data']['summary_display_policy']['current_summary_fact_ids'].append('F6')
    text=build_physician_summary_text(content,state)
    assert 'documented history:' not in text
    assert 'Previous auscultation documented wheeze [record date 2026-12-01].' in text
    assert 'Previous auscultation documented wheeze [record date 2026-11-20].' in text


@pytest.mark.parametrize('value',['returning','follow_up'])
def test_returning_profile_label_accepts_legacy_value_without_mutating_original(value):
    state,content,_=record_layout_example()
    state['context']['todays_visit']['visit_type']=value
    before=deepcopy(state)
    package=enrich_physician_package(state,content)
    assert 'Visit type: returning' in package['physician_summary']
    assert 'Visit type: follow up' not in package['physician_summary']
    assert package['patient_profile']['visit_type']=='returning'
    assert state==before


@pytest.mark.parametrize('value,expected',[
    ('2026-12-01T13:10:10.896957+00:00','2026-12-01'),
    ('2026-12-01T23:30:00-03:00','2026-12-01'),
    ('2026-12-01 13:10:10','2026-12-01'),
    ('2026-12-01','2026-12-01'),
    (None,'not recorded'),
    ('2026-12','2026-12'),
])
def test_record_date_display_preserves_source_calendar_date_without_inventing_precision(value,expected):
    from core.app.physician_summary import _record_display_date
    assert _record_display_date(value)==expected


def test_exported_list_and_live_dict_checklists_render_identically():
    items=[dict(target_id='one',priority='P1',status='known'),
           dict(target_id='two',priority='P1',status='pending')]
    content=dict(subjective={},objective=[],facts=[],safety_handoff={},outstanding_questions=[])
    listed=dict(interview_data=dict(coverage_state=items))
    mapped=dict(interview_data=dict(coverage_state={item['target_id']:item for item in items}))
    assert build_physician_summary_text(content,listed)==build_physician_summary_text(content,mapped)
    assert 'AI intake checklist' not in build_physician_summary_text(content,listed)
    assert listed['interview_data']['coverage_state'] == items


def test_compaction_preserves_clinical_qualifiers_and_separates_unknown_refusal_and_conflict():
    content = dict(subjective=dict(
        history_of_present_illness=[
            dict(text='Patient reports pain 3/10 since 20 October, relieved by rest.', fact_ids=['pain']),
            dict(text='Patient reports pain 3/10 since 20 October, relieved by rest.', fact_ids=['pain']),
            dict(text='Patient denies current chest pain.', fact_ids=['negative']),
            dict(text='Patient could not recall chest pain during previous episodes.', fact_ids=['unknown']),
            dict(text='Sexual exposure details not provided.', fact_ids=['refused']),
            dict(text='Pain began in June.', fact_ids=['old']),
            dict(text='Pain began in July.', fact_ids=['new'])],
        medications=[dict(text='Patient reports taking 5 ml last night, not 10 ml.', fact_ids=['dose']),
                     dict(text='mU and MU are distinct units.', fact_ids=[])],
        allergies=[dict(text='None.', fact_ids=[])],
        family_history=[dict(text='None.', fact_ids=[])]),
        facts=[dict(fact_id=fid, status=status, value=value) for fid,status,value in [
            ('pain','reported','Pain.'), ('negative','denied','No current chest pain.'),
            ('unknown','unknown','Previous episodes unknown.'),
            ('refused','declined','Declined sexual history.'),
            ('old','disputed','Pain began in June.'), ('new','reported','Pain began in July.'),
            ('dose','reported','5 ml last night.')]],
        objective=[], safety_handoff={}, outstanding_questions=[])
    content['facts'][5]['supersedes_fact_id'] = 'old'
    original = deepcopy(content)
    text = build_physician_summary_text(content)
    assert text.count('pain 3/10 since 20 October, relieved by rest.') == 1
    assert 'Denies current chest pain.' in text
    assert 'Unverified: Could not recall chest pain during previous episodes.' in text
    assert 'Declined: Sexual exposure details not provided.' in text
    assert 'taking 5 ml last night, not 10 ml.' in text
    assert 'mU and MU are distinct units.' in text
    assert 'Allergies: None.' in text and 'Family history: None.' in text
    assert 'Pain began in June.' not in text and 'Pain began in July.' in text
    assert content == original


def test_safety_codes_and_operational_notes_do_not_obscure_clinical_handoff():
    content = dict(subjective={}, objective=[], facts=[], outstanding_questions=[
        'Presentation-only summary defects were repaired locally.',
        'Dose unknown.', 'Dose unknown.', 'bp_systolic: 128 mmHg flagged for review.'],
        safety_handoff=dict(level='L2', requires_immediate_action=False,
            rationale='[review_after_confirmation] adult_high_pulse_recheck: Pulse 110 bpm needs review.'))
    original = deepcopy(content)
    text = build_physician_summary_text(content)
    assert 'Recorded route: L2.' in text and 'Pulse 110 bpm needs review.' in text
    assert 'systolic blood pressure: 128 mmHg flagged for review.' in text
    assert text.count('Dose unknown.') == 1
    assert 'adult_high_pulse_recheck' not in text and 'repaired locally' not in text
    assert content == original


def test_unknown_labels_are_grouped_without_erasing_other_qualifiers():
    content=dict(subjective={},facts=[],objective=[],safety_handoff={},outstanding_questions=[
        'Onset date unknown.', 'Episode duration unknown.',
        'Current chest pain denied; previous episode details unknown.',
        'Patient declined to provide the dose.', 'Family history not asked.'])
    text=build_physician_summary_text(content)
    assert 'Recorded information gaps: Onset date unknown. Episode duration unknown. Current chest pain denied; previous episode details unknown.' in text
    assert 'Patient declined to provide the dose.' in text
    assert 'Family history not asked.' in text


def test_already_topic_labelled_verification_paragraphs_are_not_collapsed():
    from core.app.physician_summary import _verification_lines
    labelled=['History of present illness — Unverified: Duration unknown.',
              'Medications — Unverified: Actual use unknown.',
              'Social history — Unverified: Exposure unknown.']
    assert _verification_lines(labelled)==labelled


def test_safety_display_preserves_urgency_unknown_qualifiers_and_metric_labels():
    content=dict(subjective={},facts=[],objective=[],
        safety_handoff=dict(rationale='[urgent_after_confirmation] adult_extreme_tachycardia_urgent: Repeat pulse 160 bpm.'),
        outstanding_questions=['[Possible infection] Fever not confirmed.',
                               'exposure_details: uncertain.', 'bp_systolic: 128 mmHg.'])
    text=build_physician_summary_text(content)
    assert 'Urgent after confirmation — Repeat pulse 160 bpm.' in text
    assert '[Possible infection] Fever not confirmed.' in text
    assert 'exposure_details: uncertain.' in text
    assert 'systolic blood pressure: 128 mmHg.' in text


def test_repeated_rule_events_do_not_repeat_a_current_handoff_rationale():
    content=dict(subjective={},facts=[],objective=[
        dict(metric='heart_rate',value=112,unit='beats/min'),
        dict(metric='heart_rate',value=110,unit='beats/min',repeat_of_measurement_id='initial')],
        safety_handoff=dict(level='L2',rationale='[review_after_confirmation] adult_high_pulse_recheck: Pulse needs review.'),
        outstanding_questions=[])
    state=dict(interview_data=dict(transcript=[
        dict(safety_assessment=dict(findings=[dict(code='adult_high_pulse_recheck',status='abnormal',message='Old pulse event.')])),
        dict(safety_assessment=dict(findings=[dict(code='adult_high_pulse_recheck',status='abnormal',message='Latest pulse event.')]))]))
    before=deepcopy(state)
    text=build_physician_summary_text(content,state)
    assert 'initial 112 beats/min, repeat 110 beats/min' in text
    assert text.count('Pulse needs review.')==1
    assert 'Old pulse event.' not in text and 'Latest pulse event.' not in text
    assert state==before
    content['safety_handoff']['rationale']=None
    text=build_physician_summary_text(content,state)
    assert 'Latest pulse event.' in text and 'Old pulse event.' not in text


def test_physician_summary_is_prepared_async_and_only_exposed_after_confirmation(setup, monkeypatch):
    client, service, received, _ = setup
    called=[]
    def forbidden(state):
        called.append(True)
        raise AssertionError('Hidden diagnosis call must remain disabled.')
    service.engine.internal_differential = forbidden
    path, first = start(client)
    response = post(client,path+'/messages',message('/summary',first['question_id']))
    assert response.status_code == 200
    run_once(service)
    preview=received[-1][1]
    validate('PatientSummaryPreview',preview)
    assert 'physician_summary' not in preview
    assert 'patient_profile' not in preview
    changed = post(client, path+'/summary-confirmations', confirmation(preview, 'request_changes'))
    assert changed.status_code == 202
    assert 'physician_summary' not in changed.json()
    run_once(service)
    latest = received[-1][1]
    assert latest['summary_version'] == 2
    assert 'physician_summary' not in latest
    # 确认和查询均不得调用文本构建函数；文本必须已由异步任务生成。
    def forbidden_generation(*args, **kwargs):
        raise AssertionError('Confirmation/GET must not generate physician text.')
    monkeypatch.setattr('core.app.service.build_physician_summary_text', forbidden_generation)
    body = confirmation(latest)
    key = 'confirmed-physician-summary'
    result = post(client, path+'/summary-confirmations', body, key)
    assert result.status_code == 202, result.text
    validate('SummaryReplyResponse', result.json())
    assert 'physician_summary' not in result.json()
    delivered = client.get(path+'/physician_summary').json()
    assert 'Subjective' in delivered['physician_summary_text']
    assert 'Objective' in delivered['physician_summary_text']
    assert delivered['confirmation_status'] == 'confirmed'
    assert_idempotent_reply(result, post(client, path+'/summary-confirmations', body, key))
    with service.store.read() as db:
        stored = service.store.load(db, path.split('/')[-1])
    package = stored['physician_summary_package']
    assert package['summary_version'] == 2
    assert 'Age: 42 years' in package['physician_summary_text']
    assert all('physician_summary' not in item['content'] for item in stored['summary_history'])
    assert not called
