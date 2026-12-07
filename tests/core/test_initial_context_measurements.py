"""Verify current baseline intake and physician-only examination handling."""
from copy import deepcopy
import json
from pathlib import Path

import pytest
from core.app.contract import APIError, validate
from core.app.worker import deliver_notifications
from test_api import setup, start, post, message, reading
from test_interview_engine import engine, ASK


# 功能：构造本次就诊已提供的前置测量背景，历史生命体征与本次读数保持分离。
def baseline_context():
    return json.loads((Path(__file__).resolve().parents[2] / 'core/contracts/examples/context-response.json').read_text())


# 功能：给后台测试替身提供当前测量包，同时按实际启动编号调整就诊关联。
def attach_context(service, value):
    service.backend.context = lambda consultation_id: dict(deepcopy(value),
        todays_visit=dict(value['todays_visit'], consultation_id=consultation_id))


# 功能：验证启动时已提供读数持久化并进入模型上下文，正常值不调用模型也不重复采集。
def test_baseline_is_loaded_once_and_saved(setup):
    client, service, _, _ = setup
    value = baseline_context()
    attach_context(service, value)
    service.engine, llm = engine([ASK])
    path, first = start(client)
    assert not llm.calls
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    assert len(state['measurements']) == 7
    assert {r['quality'] for r in state['measurements']} == {'valid'}
    post(client, path + '/messages', message('Fatigue for three days.', first['question_id']))
    context = llm.calls[-1][1]['patient_context']
    assert len(context['initial_measurements']['measurements']) == 7
    assert all(item['device'] not in ('stethoscope', 'otoscope') for item in llm.calls[-1][1]['recent_transcript'] if item['speaker'] == 'device')


# 功能：验证完整初始化包中的危急血氧立即告警，不等待首问、复测或总结模型。
def test_initial_critical_value_escalates_without_model(setup):
    client, service, received, _ = setup
    value = baseline_context()
    hypoxia = next(r for r in value['initial_measurements']['measurements'] if r['metric'] == 'spo2')
    hypoxia['value'] = 80
    attach_context(service, value)
    service.engine, llm = engine([])
    path, response = start(client)
    assert response['status'] == 'escalated'
    assert not llm.calls
    deliver_notifications(service)
    alert = received[-1][1]
    assert alert['level'] == 'L3' and alert['requires_immediate_action'] is False
    assert alert['alert_sources'][0]['measurement_id'] == hypoxia['measurement_id']
    assert client.get(path + '/status').json()['status'] == 'escalated'
    service.generate_summaries()
    deliver_notifications(service)
    summary = next(payload for endpoint, payload, _ in received if endpoint.endswith('/physician_summary'))
    assert summary['completion_reason'] == 'safety_escalation'
    assert summary['confirmation_status'] == 'not_required'
    assert any(item['measurement_id'] == hypoxia['measurement_id'] for item in summary['content']['objective'])


# 功能：验证基础测量缺失时正常开始问诊，且不向患者补问缺失的前置读数。
def test_incomplete_baseline_starts_with_immediate_missing_measurement_task(setup):
    client, service, _, _ = setup
    value = baseline_context()
    value['initial_measurements'].update(outcome='not_completed', failure_reason='Height is unavailable.')
    value['initial_measurements']['measurements'] = [item for item in value['initial_measurements']['measurements']
                                                     if item['metric'] != 'height_cm']
    attach_context(service, value)
    service.engine, llm = engine([ASK])
    response = post(client, '/v1/consultations', {'consultation_id': '11111111-1111-4111-8111-111111111111'})
    assert response.status_code == 201
    assert response.json()['action'] == 'request_measurement'
    assert response.json()['metrics'] == ['height_cm']
    assert response.json().get('device_request') is None
    assert not llm.calls
    with service.store.read() as db:
        state = service.store.load(db, '11111111-1111-4111-8111-111111111111')
    assert {item['quality'] for item in state['measurements']} == {'valid'}


# 功能：验证稳定异常从初始化原读数关联一次复测，两次异常本身不强制进入L3。
def test_initial_abnormal_repeat_links_original_readings(setup):
    client, service, received, _ = setup
    value = baseline_context()
    for r in value['initial_measurements']['measurements']:
        if r['metric'] == 'bp_systolic':r['value'] = 145
        if r['metric'] == 'bp_diastolic':r['value'] = 95
    attach_context(service, value)
    service.engine, llm = engine([ASK])
    path, task = start(client)
    assert task['action'] == 'request_measurement'
    assert task['repeat_of_request_id'] == value['initial_measurements']['collection_id']
    originals = {r['metric']:r for r in value['initial_measurements']['measurements']}
    readings = [reading(metric, originals[metric]['value'], 'mmHg', originals[metric]['measurement_id']) for metric in task['metrics']]
    for r in readings:r['measured_at'] = readings[0]['measured_at']
    response = post(client,path+'/measurements',dict(mearsument_request_id=task['mearsument_request_id'],outcome='completed',failure_reason=None,measurements=readings))
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'interviewing'
    assert response.json()['question'].endswith('Please tell me what health problem you have today.')
    assert not llm.calls
    deliver_notifications(service)
    assert received[-1][1]['level'] == 'L2'
    with service.store.read() as db:
        state = service.store.load(db, task['consultation_id'])
    assert len(state['measurements']) == 9


# 功能：验证完成包必须自洽，但整个前置测量包可以缺失且不会被伪装成正常读数。
def test_optional_baseline_contract():
    value = baseline_context()
    validate('Context',value)
    value['initial_measurements']['measurements'].pop()
    with pytest.raises(APIError):validate('Context',value)
    value['initial_measurements']['outcome'] = 'not_completed'
    value['initial_measurements']['failure_reason'] = 'Weight not yet captured.'
    validate('Context',value)
    del value['initial_measurements']
    validate('Context',value)


# 功能：验证听诊和耳镜危险词仅被记录供医生复核，不作为AI媒体解读警报来源。
@pytest.mark.parametrize('metric,text',[
    ('stethoscope_finding','Stridor with distress; shock.'),
    ('otoscope_finding','Suspected mastoiditis; altered consciousness.'),
    ('stethoscope_capture_status','completed'),('otoscope_capture_status','completed')])
def test_examination_results_do_not_trigger_alerts(setup,metric,text):
    client,service,received,_=setup
    service.engine,llm=engine([ASK])
    attach_context(service, baseline_context())
    path,_=start(client)
    response=post(client,path+'/measurements',dict(mearsument_request_id=None,outcome='completed',failure_reason=None,measurements=[reading(metric,text,'text')]))
    assert response.status_code==200,response.text
    assert response.json()['status']=='interviewing'
    deliver_notifications(service)
    assert not received
    with service.store.read() as db:state=service.store.load(db,path.split('/')[-1])
    assert next(r for r in state['measurements'] if r['metric'] == metric)['value']==text
    service.engine,_=engine([])
    follow=post(client,path+'/messages',message('I am struggling to breathe.',response.json()['question_id']))
    assert follow.json()['status']=='escalated'


def test_start_accepts_explicitly_not_provided_sex(setup):
    client, service, _, _ = setup
    context = baseline_context()
    context['patient']['sex'] = 'not provided'
    attach_context(service, context)
    _, first = start(client)
    assert first['status'] == 'interviewing'


# 功能：验证缺失或旧版unknown基础信息仍不能绕过显式的资料契约。
@pytest.mark.parametrize('field,value', [
    ('age', None), ('sex', None), ('sex', 'unknown'),
    ('pregnancy_status', None), ('pregnancy_status', 'unknown')])
def test_start_rejects_incomplete_prerequisites(setup, field, value):
    client, service, received, _ = setup
    context = baseline_context()
    if field == 'initial_measurements':
        del context[field]
    elif field == 'incomplete':
        context['initial_measurements'].update(outcome='not_completed', failure_reason='Weight unavailable.')
        context['initial_measurements']['measurements'].pop()
    elif field == 'legacy':
        context['schema_version'] = '2.1-draft.1'
        del context['initial_measurements']
    else:
        context['patient'][field] = value
    attach_context(service, context)
    service.engine, llm = engine([])
    response = post(client, '/v1/consultations', {'consultation_id': context['todays_visit']['consultation_id']})
    assert response.status_code == 503
    assert response.json()['error']['code'] == 'CONTEXT_PREREQUISITES_MISSING'
    validate('PrerequisiteError', response.json())
    details = response.json()['error']['details']
    expected_field = ('initial_measurements' if field in ('initial_measurements', 'legacy')
                      else 'initial_measurements.outcome' if field == 'incomplete' else 'patient.' + field)
    assert expected_field in details['fields']
    assert all(item['reason'] and item['field'] for item in details['issues'])
    if field == 'incomplete':
        assert 'initial_measurements.measurements.weight_kg' in details['fields']
    assert not llm.calls and not received
    with service.store.read() as db:
        assert service.store.load(db, context['todays_visit']['consultation_id']) is None


# 功能：验证关键人口信息未知时危急读数仍立即升级，不等待补全资料。
def test_critical_measurement_bypasses_demographic_gate(setup):
    client, service, received, _ = setup
    context = baseline_context()
    context['patient'].update(age=None, sex='unknown', pregnancy_status='unknown')
    next(r for r in context['initial_measurements']['measurements'] if r['metric'] == 'spo2')['value'] = 80
    attach_context(service, context)
    service.engine, llm = engine([])
    _, response = start(client)
    assert response['status'] == 'escalated'
    deliver_notifications(service)
    assert any(payload.get('level') == 'L3' for _, payload, _ in received)
    assert not llm.calls


# 功能：验证真实后台响应缺少必填字段时，也能返回可操作的字段及原因。
def test_backend_missing_prerequisite_details():
    import httpx
    from core.app.backend import BackendClient
    context = baseline_context()
    del context['patient']['age']
    context['initial_measurements']['measurements'] = [r for r in context['initial_measurements']['measurements'] if r['metric'] != 'spo2']
    backend = BackendClient('https://backend.test', 'test', httpx.MockTransport(
        lambda request: httpx.Response(200, json=context)))
    try:
        with pytest.raises(APIError) as error:
            backend.context(context['todays_visit']['consultation_id'])
        assert error.value.code == 'CONTEXT_PREREQUISITES_MISSING'
        assert error.value.details['issues'] == [
            {'field': 'patient.age', 'reason': 'missing'}]
    finally:
        backend.close()


# 功能：验证OpenAPI错误示例与实际错误结构一致，避免文档和运行响应脱节。
def test_openapi_prerequisite_error_example():
    from core.app.contract import SPEC
    example = SPEC['paths']['/v1/consultations']['post']['responses']['503']['content']['application/json']['examples']['missingPrerequisites']['value']
    validate('PrerequisiteError', example)


# 功能：省略、部分缺失及旧版背景均允许启动，不自动索要缺失的例行测量。
@pytest.mark.parametrize('mode', ['omitted', 'partial', 'legacy'])
def test_optional_baseline_allows_start(mode, setup):
    client, service, _, _ = setup
    value = baseline_context()
    if mode == 'partial':
        value['initial_measurements'].update(outcome='not_completed', failure_reason='Readings unavailable.')
        value['initial_measurements']['measurements'] = []
    else:
        value.pop('initial_measurements')
        if mode == 'legacy':
            value['schema_version'] = '2.1-draft.1'
    attach_context(service, value)
    service.engine, llm = engine([])
    _, response = start(client)
    assert response['action'] == 'request_measurement' and response['status'] == 'waiting_measurement'
    assert set(response['metrics']) == {'bp_systolic','bp_diastolic','spo2','heart_rate','temperature_c','height_cm','weight_kg'}
    assert not llm.calls


# 功能：明确不提供性别是合法背景值，启动时保留原值而非推断或报缺失。
def test_explicit_not_provided_sex_starts_without_inference(setup):
    client, service, _, _ = setup
    value = baseline_context()
    value['patient']['sex'] = 'not_provided'
    value.pop('initial_measurements')
    attach_context(service, value)
    service.engine, _ = engine([])
    _, response = start(client)
    assert response['status'] == 'waiting_measurement'
    with service.store.read() as db:
        state = service.store.load(db, response['consultation_id'])
    assert state['context']['patient']['sex'] == 'not_provided'
    validate('ConsultationPrerequisites', state['context'])
