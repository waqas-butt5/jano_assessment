"""All original device types must round-trip through the HTTP protocol."""
import pytest

from core.app.contract import APIError, validate
from core.app.devices import DEVICE_METRICS
from core.interview.baseline_interview import MedicalDevice
from core.app.worker import run_once
from test_api import assert_idempotent_reply, setup, start, post, message, reading
from test_interview_engine import engine, ASK


# 功能：验证 HTTP 设备覆盖原引擎的全部枚举，避免后续再出现仅提示支持但协议不支持。
def test_http_device_catalog_matches_original_engine():
    assert set(DEVICE_METRICS) == {device.value for device in MedicalDevice}


# 功能：验证七种原设备的模型请求都能转换成合法 HTTP 测量任务。
@pytest.mark.parametrize('device', list(DEVICE_METRICS))
def test_all_original_devices_can_be_requested(setup, device):
    client, service, _, _ = setup
    service.engine, llm = engine([dict(action='request_measurement', acknowledgement='Thank you.',
        device_request=dict(device=device, requested_measurement='Original device reading',
                            patient_instruction='Please provide the requested measurement.'))])
    path, first = start(client)
    response = post(client, path + '/messages', message('Cough for three days.', first['question_id']))
    assert response.status_code == 200, response.text
    assert response.json()['metrics'] == DEVICE_METRICS[device]
    validate('MeasurementTask', response.json())
    assert set(llm.calls[0][1]['available_medical_devices']) == set(DEVICE_METRICS)


# 功能：验证听诊和肺功能文本原样保存并进入模型及客观总结，重复提交不产生额外测量。
@pytest.mark.parametrize('device,metric,text', [
    ('stethoscope', 'stethoscope_capture_status', 'completed'),
    ('spirometer', 'spirometry', 'FEV1: 2.4 L; FVC: 3.1 L; FEV1/FVC: 0.77'),
    ('otoscope', 'otoscope_capture_status', 'completed'),
])
def test_text_device_round_trip_and_summary(setup, device, metric, text):
    client, service, _, _ = setup
    service.engine, llm = engine([dict(action='request_measurement', acknowledgement='Thank you.',
        device_request=dict(device=device, requested_measurement='Report', patient_instruction='Provide the staff report.')), ASK])
    path, first = start(client)
    task = post(client, path + '/messages', message('Cough.', first['question_id'])).json()
    body = dict(mearsument_request_id=task['mearsument_request_id'], outcome='completed', failure_reason=None,
                measurements=[reading(metric, text, 'text')])
    response = post(client, path + '/measurements', body, key='text-device-idempotency')
    assert response.status_code == 200, response.text
    repeated = post(client, path + '/measurements', body, key='text-device-idempotency')
    assert_idempotent_reply(response, repeated)
    with service.store.read() as db:
        state = service.require_state(db, first['consultation_id'])
    assert len(state['measurements']) == 8
    assert state['measurements'][-1]['value'] == text
    transcript = llm.calls[-1][1]['recent_transcript']
    assert any(text in turn.get('measurements', {}).values() for turn in transcript)
    content, _ = service.engine.summary(state)
    validate('SummaryContent', content, dependency=True)
    assert content['objective'][-1]['value'] == text
    assert content['objective'][-1]['source'] == 'manual'


# 功能：验证旧听诊文本原样保留供医生复核，任何危险词均不触发AI媒体分级。
def test_stethoscope_findings_are_retained_without_alerts(setup):
    client, service, received, _ = setup
    service.engine, llm = engine([ASK])
    path, _ = start(client)
    first = reading('stethoscope_finding', 'Stridor with distress.', 'text')
    second = reading('stethoscope_finding', 'Clear breath sounds.', 'text')
    second['measured_at'] = first['measured_at']
    response = post(client, path + '/measurements', dict(mearsument_request_id=None, outcome='completed',
                    failure_reason=None, measurements=[first, second]))
    assert response.status_code == 200
    assert response.json()['action'] == 'ask_question'
    run_once(service)
    assert not received
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    assert [item['value'] for item in state['measurements'] if item['metric'] == 'stethoscope_finding'] == [first['value'], second['value']]


# 功能：验证文字类型严格按指标区分，不把数值字符串、错误单位或空白报告当成有效读数。
@pytest.mark.parametrize('metric,value,unit', [
    ('temperature_c', '37.0', '°C'), ('stethoscope_finding', 12, 'text'),
    ('spirometry', 'FEV1: 2.4 L', 'L'), ('stethoscope_finding', '   ', 'text'),
    ('spirometry', None, 'text'), ('otoscope_finding', '   ', 'text'),
    ('otoscope_finding', 12, 'text'), ('otoscope_finding', 'Right ear finding.', 'mmHg'),
])
def test_measurement_types_and_units_are_checked(metric, value, unit):
    body = dict(mearsument_request_id=None, outcome='completed', failure_reason=None,
                measurements=[reading(metric, value, unit)])
    with pytest.raises(APIError):
        validate('MeasurementSubmission', body)


# 功能：验证一般听诊发现仅记录复核需求，不发送临床分级警报。
def test_noncritical_stethoscope_finding_keeps_interview_open(setup):
    client, service, received, _ = setup
    service.engine, llm = engine([ASK])
    path, _ = start(client)
    response = post(client, path + '/measurements', dict(mearsument_request_id=None, outcome='completed',
                    failure_reason=None, measurements=[reading('stethoscope_finding', 'Bilateral wheeze.', 'text')]))
    assert response.status_code == 200
    assert response.json()['status'] == 'interviewing'
    assert response.json()['action'] == 'ask_question'
    run_once(service)
    assert not received
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    assert state['interview_data']['review_required'] is True
