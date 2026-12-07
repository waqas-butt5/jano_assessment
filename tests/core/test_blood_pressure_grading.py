"""Check agreed adult BP grading and pre-supplied pregnancy background."""
from copy import deepcopy

import pytest

from core.app.contract import validate
from core.app.worker import deliver_notifications
from core.app.pre_intake import INTRODUCTION
from core.interview.clinical_safety import MeasurementSafetyEngine, SafetyAction
from test_api import setup, start, post, message, reading
from test_interview_engine import engine, ASK


# 功能：直接检查成人血压分级，覆盖收缩压或舒张压单独越界和阈值边界。
@pytest.mark.parametrize('systolic,diastolic,expected', [
    (139, 89, SafetyAction.ACCEPT), (140, 89, SafetyAction.FLAG),
    (139, 90, SafetyAction.FLAG), (179, 119, SafetyAction.FLAG),
    (180, 80, SafetyAction.ESCALATE), (120, 120, SafetyAction.ESCALATE),
    (180, 120, SafetyAction.ESCALATE),
])
def test_confirmed_adult_bp_boundaries(systolic, diastolic, expected):
    result = MeasurementSafetyEngine().assess(
        device='blood_pressure_monitor', measurements={'blood_pressure': f'{systolic}/{diastolic}'},
        quality_status=None, patient_context={'age': 42, 'pregnancy_status': 'not_pregnant'},
        prior_abnormal_counts={'blood_pressure_monitor:systolic_bp': 1,
                               'blood_pressure_monitor:diastolic_bp': 1}, confirmed_repeat=True)
    assert result.action == expected
    if expected == SafetyAction.ESCALATE:
        assert any(item.level == 'L3' for item in result.findings)
    if expected == SafetyAction.FLAG:
        assert any(item.level == 'L2' for item in result.findings)
        assert not any(item.level == 'L3' for item in result.findings)


# 功能：验证严重首测仍需确认，不能仅因数值较高就套用复测后规则。
def test_first_severe_bp_requests_repeat():
    result = MeasurementSafetyEngine().assess(
        device='blood_pressure_monitor', measurements={'blood_pressure': '185/125'},
        quality_status=None, patient_context={'age': 42, 'pregnancy_status': 'not_pregnant'},
        prior_abnormal_counts={})
    assert result.action == SafetyAction.REPEAT


# 功能：验证孕妇和儿童不使用新增成人复测分级，未知女性也不视为明确未孕。
@pytest.mark.parametrize('context,expected', [
    ({'age': 29, 'pregnancy_status': 'pregnant'}, SafetyAction.ESCALATE),
    ({'age': 16, 'sex': 'F', 'pregnancy_status': 'not_pregnant'}, SafetyAction.FLAG),
    ({'age': 42, 'sex': 'F', 'pregnancy_status': 'prefer_not_to_say'}, SafetyAction.FLAG),
    ({'age': 42, 'sex': 'M'}, SafetyAction.ESCALATE),
])
def test_population_rules_remain_separate(context, expected):
    result = MeasurementSafetyEngine().assess(
        device='blood_pressure_monitor', measurements={'blood_pressure': '185/125'},
        quality_status=None, patient_context=context,
        prior_abnormal_counts={'blood_pressure_monitor:systolic_bp': 1,
                               'blood_pressure_monitor:diastolic_bp': 1}, confirmed_repeat=True)
    assert result.action == expected
    if context.get('pregnancy_status') == 'pregnant':
        assert any(item.level == 'L4' for item in result.findings)


# 功能：构造具有复测来源关联的血压提交，两项读数保留各自原始编号。
def bp_submission(systolic, diastolic, previous=None, task_id=None):
    rows = [reading('bp_systolic', systolic, 'mmHg'), reading('bp_diastolic', diastolic, 'mmHg')]
    for index, row in enumerate(rows):
        row['measured_at'] = rows[0]['measured_at']
        if previous:
            row['repeat_of_measurement_id'] = previous['measurements'][index]['measurement_id']
    return dict(mearsument_request_id=task_id, outcome='completed', failure_reason=None, measurements=rows)


# 功能：端到端验证L2继续问诊，L3停止并交接，正常复测不报警，且保留原始结果。
@pytest.mark.parametrize('repeat_bp,level', [((145, 95), 'L2'), ((185, 125), 'L3'),
                                            ((120, 120), 'L3'), ((120, 80), None)])
def test_repeat_bp_http_flow(setup, repeat_bp, level):
    client, service, received, _ = setup
    service.engine, llm = engine([ASK])
    path, _ = start(client)
    from test_initial_context_measurements import baseline_context, attach_context
    value = baseline_context()
    value['initial_measurements']['measurements'] = [r for r in value['initial_measurements']['measurements'] if r['metric'] not in ('bp_systolic', 'bp_diastolic')]
    value['initial_measurements'].update(outcome='not_completed', failure_reason='BP is supplied separately.')
    # 使用新的咨询避免已有正常血压与本次复测来源混用。
    attach_context(service, value)
    path, task = start(client)
    first = bp_submission(145, 80, task_id=task['mearsument_request_id'])
    initial = post(client, path + '/measurements', first)
    assert initial.json()['action'] == 'request_measurement'
    repeated = bp_submission(*repeat_bp, previous=first, task_id=initial.json()['mearsument_request_id'])
    response = post(client, path + '/measurements', repeated)
    assert response.status_code == 200, response.text
    deliver_notifications(service)
    alerts = [payload for endpoint, payload, _ in received if endpoint.endswith('/alerts')]
    if level is None:
        assert not alerts
    else:
        assert alerts[-1]['level'] == level
    if level == 'L3':
        assert response.json()['status'] == 'escalated'
        assert not llm.calls  # Neither repeat nor escalation waits for a model.
        service.generate_summaries()
        deliver_notifications(service)
        handoff = received[-1][1]
        assert handoff['completion_reason'] == 'safety_escalation'
        assert handoff['confirmation_status'] == 'not_required'
    else:
        assert response.json()['status'] == 'interviewing'
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    assert len(state['measurements']) == 9
    assert [item['value'] for item in state['measurements'][-4:]] == [145, 80, *repeat_bp]


# 功能：新血压序列不得沿用之前异常计数而跳过首次确认。
def test_new_bp_sequence_does_not_reuse_old_counts(setup):
    client, service, _, _ = setup
    service.engine, _ = engine([ASK])
    path, _ = start(client)
    first = bp_submission(145, 95)
    result = post(client, path + '/measurements', first).json()
    repeated = bp_submission(120, 80, previous=first, task_id=result['mearsument_request_id'])
    assert post(client, path + '/measurements', repeated).status_code == 200
    result = post(client, path + '/measurements', bp_submission(185, 125))
    assert result.json()['action'] == 'request_measurement'


# 功能：设置真实后台Context替身，明确验证未提供怀孕状态时的开场流程。
def unknown_female_context(service):
    original = service.backend.context

    # 功能：只移除怀孕状态，保留原接口的其他合法背景字段。
    def without_status(consultation_id):
        value = deepcopy(original(consultation_id))
        value['patient'].pop('pregnancy_status', None)
        return value

    service.backend.context = without_status


# 功能：核对四种基础资料值直接进入问诊上下文，且不生成怀孕确认问题。
@pytest.mark.parametrize('status', [
    'not_pregnant', 'pregnant', 'not_applicable', 'prefer_not_to_say'
])
def test_pregnancy_status_is_pre_supplied_basic_information(setup, status):
    client, service, _, _ = setup
    service.engine, llm = engine([])
    original = service.backend.context

    def with_status(consultation_id):
        value = deepcopy(original(consultation_id))
        value['patient']['pregnancy_status'] = status
        return value

    service.backend.context = with_status
    path, first = start(client)
    assert first['question'].startswith(INTRODUCTION)
    assert first['question'].endswith('Please tell me what health problem you have today.')
    assert 'pregnan' not in first['question'].lower()
    assert not llm.calls
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    assert state['context']['patient']['pregnancy_status'] == status
    assert not state.get('safety_profile')
    restored = service.engine.restore(state)
    assert restored.patient_context['pregnancy_status'] == status
    if status == 'pregnant':
        assert service.engine.measurement_safety.profile(restored.patient_context) == 'pregnant'


# 功能：缺少基础人口字段仍返回具体错误，测量可选不改变人口信息要求。
def test_missing_profile_returns_demographic_error(setup):
    client, service, _, _ = setup
    service.engine, llm = engine([])
    unknown_female_context(service)
    from core.app.engine import new_id
    response = post(client, '/v1/consultations', {'consultation_id': new_id()})
    assert response.status_code == 503
    assert 'patient.pregnancy_status' in response.json()['error']['details']['fields']
    assert not llm.calls


# 功能：新增安全背景字段仍须通过类型和固定值校验，不接收出生日期等未授权字段。
def test_optional_safety_background_schema():
    from core.app.contract import APIError
    patient = {'patient_id': '00000000-0000-4000-8000-000000000001',
               'pregnancy_status': 'pregnant', 'age_days': 10000}
    validate('Patient', patient)
    for field, value in [('pregnancy_status', 'maybe'), ('age_days', -1), ('date_of_birth', '2000-01-01')]:
        invalid = dict(patient, **{field: value})
        with pytest.raises(APIError):
            validate('Patient', invalid)


# 功能：明确标记非有效复测时，不能仅凭旧计数触发新增成人L3。
def test_unconfirmed_repeat_does_not_use_confirmed_level():
    result = MeasurementSafetyEngine().assess(
        device='blood_pressure_monitor', measurements={'blood_pressure': '185/125'},
        quality_status=None, patient_context={'age': 42, 'pregnancy_status': 'not_pregnant'},
        prior_abnormal_counts={'blood_pressure_monitor:systolic_bp': 1,
                               'blood_pressure_monitor:diastolic_bp': 1}, confirmed_repeat=False)
    assert result.action == SafetyAction.FLAG
    assert not any(item.level == 'L3' for item in result.findings)
