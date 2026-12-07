"""Numerical boundary and HTTP regressions for the received measurement protocols."""
import hashlib
import json
from pathlib import Path

import pytest
from core.interview.clinical_safety import MeasurementSafetyEngine, SafetyAction
from core.app.worker import deliver_notifications
from test_api import setup, start, post, message, reading
from test_interview_engine import engine, ASK, MEASURE
from test_initial_context_measurements import baseline_context, attach_context


# 功能：核对成人危急读数首次即L3，以及相邻边界不会被误判为L3。
@pytest.mark.parametrize('device,metric,value,urgent', [
    ('pulse_oximeter','pulse_rate',39,True), ('pulse_oximeter','pulse_rate',40,False),
    ('pulse_oximeter','pulse_rate',130,False), ('pulse_oximeter','pulse_rate',131,True),
    ('thermometer','temperature_c',35,True), ('thermometer','temperature_c',35.1,False),
    ('thermometer','temperature_c',39.9,False), ('thermometer','temperature_c',40,True),
    ('pulse_oximeter','oxygen_saturation',92,True), ('pulse_oximeter','oxygen_saturation',93,False),
])
def test_adult_urgent_boundaries(device, metric, value, urgent):
    result = MeasurementSafetyEngine().assess(device=device, measurements={metric:value},
        quality_status='valid', patient_context={'age':40}, prior_abnormal_counts={})
    assert (result.action == SafetyAction.ESCALATE) == urgent
    if urgent:
        assert result.findings[0].level == 'L3'
        assert result.repeat_instruction is None


# 功能：儿童低氧不自动升级L4，正常性别或未提供性别均使用相同血氧规则。
@pytest.mark.parametrize('sex', ['M','F','not_provided','not provided'])
def test_pediatric_low_spo2_is_l3(sex):
    result = MeasurementSafetyEngine().assess(device='pulse_oximeter',
        measurements={'oxygen_saturation':92}, quality_status='valid',
        patient_context={'age':5,'sex':sex}, prior_abnormal_counts={})
    assert result.action == SafetyAction.ESCALATE
    assert result.findings[0].level == 'L3'


# 功能：孕妇收缩压或舒张压任一达到严重范围，均直接L4。
@pytest.mark.parametrize('bp', [{'systolic_bp':160,'diastolic_bp':80}, {'systolic_bp':120,'diastolic_bp':110}])
def test_pregnant_severe_bp_remains_l4(bp):
    result = MeasurementSafetyEngine().assess(device='blood_pressure_monitor', measurements=bp,
        quality_status='valid', patient_context={'age':30,'pregnancy_status':'pregnant'},
        prior_abnormal_counts={})
    assert result.action == SafetyAction.ESCALATE
    assert any(f.level == 'L4' for f in result.findings)


# 功能：婴儿发热或新生儿低温本身代表紧急面诊，不在无危急症状证据时自动变成L4。
@pytest.mark.parametrize('days,temp', [(60,38),(20,35.9)])
def test_infant_temperature_alone_is_l3(days,temp):
    result = MeasurementSafetyEngine().assess(device='thermometer', measurements={'temperature_c':temp},
        quality_status='valid', patient_context={'age':0,'age_days':days}, prior_abnormal_counts={})
    assert result.action == SafetyAction.ESCALATE
    assert all(f.level != 'L4' for f in result.findings)
    assert any(f.level == 'L3' for f in result.findings)


# 功能：基线中的有效危急读数无需模型和复测，警报及异步摘要均保留明确L3。
@pytest.mark.parametrize('metric,value', [('spo2',92),('heart_rate',131),('temperature_c',40)])
def test_baseline_urgent_readings_use_l3_http(setup,metric,value):
    client,service,received,_=setup
    context=baseline_context()
    next(r for r in context['initial_measurements']['measurements'] if r['metric']==metric)['value']=value
    attach_context(service,context)
    service.engine,llm=engine([])
    _,result=start(client)
    assert result['status']=='escalated'
    assert not llm.calls
    deliver_notifications(service)
    alert=next(payload for endpoint,payload,_ in received if endpoint.endswith('/alerts'))
    assert alert['level']=='L3' and alert['requires_immediate_action'] is False
    service.generate_summaries()
    deliver_notifications(service)
    summary=next(payload for endpoint,payload,_ in received if endpoint.endswith('/physician_summary'))
    assert summary['completion_reason']=='safety_escalation'
    assert summary['confirmation_status']=='not_required'


# 功能：问诊中的额外危急读数和基线使用相同规则，不能只在启动时处理。
def test_additional_measurement_uses_l3_without_repeat(setup):
    client,service,received,_=setup
    service.engine,llm=engine([dict(action='request_measurement', acknowledgement='Thank you.',
        device_request=dict(device='pulse_oximeter',requested_measurement='oxygen saturation and pulse',
            patient_instruction='Please measure oxygen saturation and pulse.'))])
    path,first=start(client)
    task=post(client,path+'/messages',message('Cough.',first['question_id'])).json()
    readings=[reading('spo2',98,'%'),reading('heart_rate',131,'beats/min')]
    for item in readings:item['measured_at']=readings[0]['measured_at']
    response=post(client,path+'/measurements',dict(mearsument_request_id=task['mearsument_request_id'],
        outcome='completed',failure_reason=None,measurements=readings))
    assert response.status_code==200,response.text
    assert response.json()['status']=='escalated' and response.json()['level']=='L3'
    assert len(llm.calls)==1


# 功能：正常基线不否定患者之后报告的严重呼吸危险，仍可由本地规则立即触发L4。
def test_emergency_symptoms_remain_independent_of_normal_baseline(setup):
    client,service,received,_=setup
    attach_context(service,baseline_context())
    service.engine,llm=engine([])
    path,first=start(client)
    response=post(client,path+'/messages',message('I am struggling to breathe and cannot speak in full sentences.',first['question_id']))
    assert response.json()['level']=='L4'
    assert not llm.calls


# Source Word files stay in the development repo, not in this delivery.
# Their actual hashes were checked there before packaging. Here check that
# the exact source-verified rule resource and provenance metadata were retained.
def test_source_verified_rules_and_provenance_are_preserved():
    rules=MeasurementSafetyEngine().rules
    root=Path(__file__).resolve().parents[2]
    for source in rules['source_documents']:
        assert source['path'].endswith('.docx')
        assert len(source['sha256']) == 64
        int(source['sha256'], 16)
    manifest = json.loads((root/'docs/delivery/DELIVERY_MANIFEST.json').read_text())
    item = next(item for item in manifest['copied_files']
                if item['target'] == 'core/interview/clinical_rules/measurement_rules.json')
    assert hashlib.sha256((root/item['target']).read_bytes()).hexdigest() == item['sha256']
