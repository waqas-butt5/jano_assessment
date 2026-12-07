"""Verify complete context retrieval, model grounding and legacy compatibility."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from core.app.backend import BackendClient
from core.app.contract import APIError, validate
from core.app.summary_mapping import map_summary, repair_summary_mapping
from core.interview.baseline_interview import (
    BaselineClinicianSummary, BaselineFactStatus, BaselineSummaryFact,
    PhysicianSummarySection,
)
from test_api import setup, start, post, message
from test_interview_engine import engine, ASK
from tests.support.lab import lab

EXAMPLE = Path(__file__).resolve().parents[2] / 'core/contracts/examples/context-response.json'


# 功能：读取经过协议验证的完整合成背景，作为后台对接和模型消费测试的共同示例。
def full_context():
    return json.loads(EXAMPLE.read_text())


@pytest.mark.parametrize('value',['first','returning','follow_up'])
def test_backend_and_contract_use_canonical_returning_visit_label(value):
    context=full_context()
    context['todays_visit']['visit_type']=value
    context['recent_consultations'][0]['visit_type']=value
    before=deepcopy(context)
    validate('Context',context)
    validate('ConsultationPrerequisites',context)
    cid=context['todays_visit']['consultation_id']
    backend=BackendClient('https://backend.test','test',httpx.MockTransport(
        lambda request:httpx.Response(200,json=context)))
    try:
        actual=backend.context(cid)
    finally:
        backend.close()
    expected='returning' if value=='follow_up' else value
    assert actual['todays_visit']['visit_type']==expected
    assert actual['recent_consultations'][0]['visit_type']==expected
    validate('Context',actual)
    assert context==before


@pytest.mark.parametrize('value',['returning','follow_up'])
def test_manual_registration_saves_returning_not_follow_up(lab,value):
    from core.app.engine import new_id
    client,backend,_=lab
    cid=new_id()
    result=post(client,'/testing/api/consultations',dict(
        consultation_id=cid,age=34,sex='M',visit_type=value))
    assert result.status_code==200,result.text
    context=backend.get('/ai/consultations/'+cid+'/context').json()
    assert context['todays_visit']['visit_type']=='returning'


@pytest.mark.parametrize('text,speaker,duplicate,expected',[
    ('Measurement not_completed: The recording is unavailable.','system',False,True),
    ('Measurement declined: Patient declined the recording.','system',False,True),
    ('Measurement not_completed: The recording is unavailable.','assistant',False,False),
    ('A test was requested.','system',False,False),
    ('Measurement not_completed: The recording is unavailable.','system',True,False),
])
def test_saved_acquisition_outcome_gets_exact_record_source_not_invented_measurement(setup,text,speaker,duplicate,expected):
    client,service,_,_=setup
    service.engine,_=engine([ASK])
    path,first=start(client)
    with service.store.read() as db:
        state=service.store.load(db,first['consultation_id'])
    before=deepcopy(state)
    index=len(state['interview_data']['transcript'])
    turn=dict(turn_id='U901',speaker=speaker,text=text)
    state['interview_data']['transcript'].append(turn)
    if duplicate:
        state['interview_data']['transcript'].append(deepcopy(turn))
    session=service.engine.restore(state)
    evidence=state['interview_data']['evidence']
    assert ('U901' in evidence)==expected
    if expected:
        ref=evidence['U901'][0]
        validate('SourceRef',ref)
        assert ref['kind']=='record' and ref['record_table']=='consultations'
        assert ref['source_id']==state['consultation_id']
        assert ref['field_path']==f'interview_data.transcript[{index}].text'
        saved=next(row for row in session.patient_context['api_record_evidence'] if row['turn_id']=='U901')
        assert saved['record']['text']==text
        assert saved['record']['scope']=='current_consultation_measurement_outcome'
        assert state['measurements']==before['measurements']
    with service.store.read() as db:
        assert service.store.load(db,first['consultation_id'])==before


# 功能：验证新版文档类别和可用状态必须一起返回，旧版仍允许缺省该类别。
def test_complete_and_legacy_context_contract():
    value = full_context()
    validate('Context', value)
    for field in ('documents', 'availability'):
        invalid = deepcopy(value)
        if field == 'documents':
            del invalid['documents']
        else:
            del invalid['availability']['documents']
        with pytest.raises(APIError):
            validate('Context', invalid)
    legacy = deepcopy(value)
    legacy['schema_version'] = '2.1-draft.1'
    del legacy['documents']
    del legacy['availability']['documents']
    validate('Context', legacy)
    backend = BackendClient('https://backend.test', 'test', httpx.MockTransport(
        lambda request: httpx.Response(200, json=legacy)))
    try:
        loaded = backend.context(value['todays_visit']['consultation_id'])
    finally:
        backend.close()
    assert loaded['documents'] == []
    assert loaded['availability']['documents'] == 'not_recorded'


# 功能：禁止通过医疗文档和变更记录传入文件链接或未允许的直接身份字段。
def test_document_and_history_privacy_fields():
    value = full_context()
    value['documents'][0]['file_url'] = 'https://files.test/private.pdf'
    with pytest.raises(APIError):
        validate('Context', value)
    value = full_context()
    value['changes_since_last_visit'][0]['old_values']['prescribed_by'] = 'Person name'
    with pytest.raises(APIError):
        validate('Context', value)


# 功能：验证完整背景进入实际模型请求，文档和变更记录可追溯，历史转录遵守授权。
def test_context_records_reach_model_with_sources(setup):
    client, service, _, _ = setup
    example = full_context()

    # 功能：模拟后台按请求编号提供完整背景，并返回一段不应传给模型的未授权历史转录。
    def background(consultation_id):
        value = deepcopy(example)
        value['todays_visit']['consultation_id'] = consultation_id
        value['recent_consultations'][0]['transcript'] = 'Unconsented transcript must be excluded.'
        return value

    service.backend.context = background
    service.engine, llm = engine([ASK])
    path, first = start(client)
    response = post(client, path + '/messages', message('I feel tired.', first['question_id']))
    assert response.status_code == 200
    context = llm.calls[-1][1]['patient_context']
    assert context['documents'][0]['extracted_text'] == example['documents'][0]['extracted_text']
    assert context['recent_consultations'][0]['transcript'] is None
    assert 'Unconsented transcript' not in json.dumps(context)
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    evidence = state['interview_data']['evidence']
    for category, id_field, table in [('documents', 'document_id', 'documents'),
                                      ('changes_since_last_visit', 'history_id', 'record_history')]:
        record_id = example[category][0][id_field]
        turn_id = 'R:' + category + ':' + record_id
        assert evidence[turn_id][0]['source_id'] == record_id
        assert evidence[turn_id][0]['record_table'] == table
        fact = SimpleNamespace(category='past_medical_history', statement='Historical information supplied by backend.',
            source_turn_ids=[turn_id], status=BaselineFactStatus.RECORD_SUPPLIED,
            supersedes_fact_id=None, corrects_source_turn_ids=[])
        content = map_summary(state, SimpleNamespace(facts=[fact], unresolved_information=[], safety_flags=[]))
        validate('SummaryContent', content)
        assert content['facts'][0]['source_refs'][0]['record_table'] == table


# 功能：验证不可用、未授权和未记录的文档不会提供给模型，错误记录也不会作为有效证据。
@pytest.mark.parametrize('availability', ['not_authorized', 'unavailable', 'not_recorded', 'available'])
def test_document_availability_and_error_filter(setup, availability):
    client, service, _, _ = setup
    value = full_context()
    value['availability']['documents'] = availability
    value['documents'][0]['status'] = 'entered_in_error'
    service.backend.context = lambda consultation_id: dict(deepcopy(value),
        todays_visit=dict(value['todays_visit'], consultation_id=consultation_id))
    service.engine, llm = engine([ASK])
    path, first = start(client)
    response = post(client, path + '/messages', message('I feel tired.', first['question_id']))
    assert response.status_code == 200
    assert llm.calls[-1][1]['patient_context']['documents'] == []


# 功能：验证仍然有效的文档也必须服从类别授权状态，不能仅依靠单条记录状态过滤。
def test_unavailable_active_document_is_not_used(setup):
    client, service, _, _ = setup
    value = full_context()
    value['availability']['documents'] = 'not_authorized'
    service.backend.context = lambda consultation_id: dict(deepcopy(value),
        todays_visit=dict(value['todays_visit'], consultation_id=consultation_id))
    service.engine, llm = engine([ASK])
    path, first = start(client)
    post(client, path + '/messages', message('I feel tired.', first['question_id']))
    assert llm.calls[-1][1]['patient_context']['documents'] == []


# 功能：单条无法溯源的总结事实只被剔除，其他有证据事实仍能生成可核对总结。
def test_summary_mapping_repairs_individual_invalid_fact():
    state = {
        'summary_history': [],
        'interview_data': {
            'evidence': {
                'P1': [dict(kind='patient_message', source_id='source-1', occurred_at=None,
                            field_path=None, record_table=None, version=None)],
            },
            'safety_flags': [],
        },
        'measurements': [],
        'safety': dict(level=None, alert_id=None, requires_immediate_action=False, rationale=None),
        'audit': [],
        'context': {'consent_recording': False},
    }
    summary = BaselineClinicianSummary(
        patient_summary_points=['You reported cough.', 'Unsupported invented detail.'],
        chief_concern='Cough',
        concise_narrative='Patient reports cough.',
        physician_summary_sections=[
            PhysicianSummarySection(heading='Consultation context', points=['Test intake.']),
            PhysicianSummarySection(heading='Subjective - Chief concern', points=['Cough.']),
            PhysicianSummarySection(heading='Safety and handoff', points=['Clinician review.']),
        ],
        facts=[
            BaselineSummaryFact(category='chief_complaint', statement='Patient reports cough.',
                                source_turn_ids=['P1'], status=BaselineFactStatus.REPORTED),
            BaselineSummaryFact(category='history_of_present_illness', statement='Unsupported invented detail.',
                                source_turn_ids=['P99'], status=BaselineFactStatus.REPORTED),
        ],
    )
    repaired, actions = repair_summary_mapping(state, summary)
    assert repaired is not None
    assert [fact.statement for fact in repaired.facts] == ['Patient reports cough.']
    assert 'Unsupported invented detail' not in repaired.patient_facing_summary
    assert any(item['action'] == 'fact_removed' for item in actions)
    content = map_summary(state, repaired)
    assert content['subjective']['chief_complaint'][0]['text'] == 'Patient reports cough.'


# 功能：防止历史转录通过变更前后值绕过授权，并排除嵌套历史就诊中的错误测量。
def test_history_transcript_and_nested_error_records_are_filtered(setup):
    client, service, _, _ = setup
    value = full_context()
    change = value['changes_since_last_visit'][0]
    change.update(table_name='consultations', changed_fields=['transcript'],
                  old_values={'transcript': 'Unconsented old transcript.'},
                  new_values={'transcript': 'Unconsented new transcript.', 'consent_recording': False})
    value['recent_consultations'][0]['vitals']['status'] = 'entered_in_error'
    value['recent_consultations'][0]['labs_reviewed'] = [dict(value['lab_results'][0], status='entered_in_error')]
    validate('Context', value)
    service.backend.context = lambda consultation_id: dict(deepcopy(value),
        todays_visit=dict(value['todays_visit'], consultation_id=consultation_id))
    service.engine, llm = engine([ASK])
    path, first = start(client)
    post(client, path + '/messages', message('I feel tired.', first['question_id']))
    context = llm.calls[-1][1]['patient_context']
    assert 'Unconsented' not in json.dumps(context)
    assert context['recent_consultations'][0]['vitals'] is None
    assert context['recent_consultations'][0]['labs_reviewed'] == []


# 功能：验证新病人示例可以在历史数组为空且摘要为null时满足正式启动要求。
def test_new_patient_example_is_complete_without_history():
    from core.app.contract import SPEC, prerequisite_issues
    value = json.loads(EXAMPLE.with_name('context-new-patient.json').read_text())
    validate('Context', value)
    validate('ConsultationPrerequisites', value)
    assert not prerequisite_issues(value)
    assert value['todays_visit']['visit_type'] == 'first'
    assert value['patient']['summary'] is None
    assert value['patient']['summary_generated_at'] is None
    assert all(value[category] == [] for category in value['availability'])
    assert all(status == 'not_recorded' for status in value['availability'].values())
    documented = SPEC['paths']['/ai/consultations/{consultation_id}/context']['get']['responses']['200']['content']['application/json']['examples']['newPatient']['value']
    assert documented == value


# 功能：空历史不能用null代替数组；新病人身份不应绕过基础资料及测量的必填门槛。
@pytest.mark.parametrize('field', ['allergies', 'conditions', 'documents', 'age', 'sex', 'pregnancy_status', 'initial_measurements'])
def test_new_patient_missing_or_null_required_fields(field):
    value = json.loads(EXAMPLE.with_name('context-new-patient.json').read_text())
    if field in ('age', 'sex', 'pregnancy_status'):
        value['patient'][field] = None
        schema = 'ConsultationPrerequisites'
    else:
        value[field] = None
        schema = 'Context'
    with pytest.raises(APIError):
        validate(schema, value)
