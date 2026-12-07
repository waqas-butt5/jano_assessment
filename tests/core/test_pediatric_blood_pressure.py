"""Check published pediatric BP anchors, uncertainty and HTTP height provenance."""
import math

import pytest

from core.interview.pediatric_blood_pressure import PediatricBloodPressureReference
from core.interview.clinical_safety import MeasurementSafetyEngine, SafetyAction
from core.app.engine import new_id
from core.app.worker import deliver_notifications
from test_api import setup, start, post, reading
from test_interview_engine import engine, ASK
from test_blood_pressure_grading import bp_submission


# 功能：使用人工核对过的指南表4/5四个页面锚点，避免仅用实现自身生成预期值。
@pytest.mark.parametrize('sex,age,height,p90,p95', [
    ('M', 1, 82.4, (100, 53), (103, 55)),
    ('M', 8, 131, (110, 71), (114, 74)),
    ('F', 1, 80.8, (100, 56), (103, 60)),
    ('F', 8, 130.6, (110, 72), (113, 74)),
    ('M', 12, 165.5, (122, 76), (128, 79)),
    ('F', 12, 154.8, (118, 75), (122, 78)),
])
def test_published_table_anchors(sex, age, height, p90, p95):
    result = PediatricBloodPressureReference().classify(
        age_years=age, sex=sex, height_cm=height, systolic=100, diastolic=50)
    column = result['reference_columns'][0]
    assert tuple(column['p90'].values()) == p90
    assert tuple(column['p95'].values()) == p95
    assert result['height_percentile_bounds'] in ([50, 50], [95, 95])
    assert result['is_diagnosis'] is False


# 功能：验证百分位分界的等于条件及收缩压、舒张压任一达到较高级别时的分类。
@pytest.mark.parametrize('systolic,diastolic,category', [
    (109, 70, 'below_high_bp_thresholds'), (110, 70, 'elevated_range'),
    (109, 71, 'elevated_range'), (114, 60, 'stage_1_range'),
    (100, 74, 'stage_1_range'), (126, 60, 'stage_2_range'),
    (100, 86, 'stage_2_range'),
])
def test_reading_category_boundaries(systolic, diastolic, category):
    result = PediatricBloodPressureReference().classify(
        age_years=8, sex='M', height_cm=131, systolic=systolic, diastolic=diastolic)
    assert result['category'] == category


# 功能：身高介于两列时保留上下界，分类冲突不采用伪造的插值百分位。
def test_height_bracketing_preserves_uncertainty():
    reference = PediatricBloodPressureReference()
    result = reference.classify(age_years=8, sex='M', height_cm=129, systolic=113, diastolic=60)
    assert result['category'] == 'boundary_uncertain'
    assert set(result['possible_categories']) == {'elevated_range', 'stage_1_range'}
    assert result['height_percentile_bounds'] == [25, 50]
    agreed = reference.classify(age_years=8, sex='M', height_cm=129, systolic=100, diastolic=60)
    assert agreed['category'] == 'below_high_bp_thresholds'


# 功能：缺少必要资料、超出适用范围、无效数值时不返回正常或套用成人阈值。
@pytest.mark.parametrize('changes', [
    {'age_years': 0.9}, {'age_years': 13}, {'age_years': None},
    {'sex': 'unknown'}, {'sex': None}, {'height_cm': None}, {'height_cm': 100},
    {'height_cm': 170}, {'height_cm': math.nan}, {'systolic': math.inf},
    {'diastolic': None}, {'systolic': True}, {'systolic': 60, 'diastolic': 90},
])
def test_unsupported_inputs_require_review(changes):
    args = dict(age_years=8, sex='M', height_cm=131, systolic=100, diastolic=60)
    args.update(changes)
    assert PediatricBloodPressureReference().classify(**args)['category'] == 'not_evaluable'


# 功能：核对原始数据完整性、年龄覆盖和95百分位加12的算术一致性。
def test_reference_data_structure():
    data = PediatricBloodPressureReference().reference
    assert len(data['source_pdf_sha256']) == 64
    for sex in ['M', 'F']:
        assert set(data['tables'][sex]) == set(map(str, range(1, 13)))
        for row in data['tables'][sex].values():
            assert len(row['height_cm']) == 7
            assert all(a < b for a, b in zip(row['height_cm'], row['height_cm'][1:]))
            for metric in ['systolic', 'diastolic']:
                assert row['p95_plus_12'][metric] == [value + 12 for value in row['p95'][metric]]


# 功能：验证底层已使用儿童参考表，仍保留待确认的L3映射而不擅自启用。
def test_safety_engine_uses_reference_without_inventing_l3():
    safety = MeasurementSafetyEngine()
    args = dict(device='blood_pressure_monitor', quality_status=None,
                patient_context={'age': 8, 'sex': 'M', 'height_cm': 131},
                prior_abnormal_counts={})
    normal = safety.assess(measurements={'blood_pressure': '100/60'}, **args)
    assert normal.action == SafetyAction.ACCEPT
    first = safety.assess(measurements={'blood_pressure': '126/86'}, **args)
    assert first.action == SafetyAction.REPEAT
    assert first.findings[0].reference['category'] == 'stage_2_range'
    args['prior_abnormal_counts'] = {'blood_pressure_monitor:blood_pressure': 1}
    confirmed = safety.assess(measurements={'blood_pressure': '126/86'}, **args)
    assert confirmed.action == SafetyAction.FLAG
    assert not any(item.level == 'L3' for item in confirmed.findings)


# 功能：设置固定儿科背景，不从成年患者背景或历史病历猜测儿童资料。
def pediatric_backend(service):
    original = service.backend.context

    # 功能：仅为当前测试提供8岁男童的结构化后台资料。
    def context(consultation_id):
        value = original(consultation_id)
        value['patient'].update(age=8, sex='M')
        value['patient']['pregnancy_status'] = 'not_pregnant'
        for item in value['initial_measurements']['measurements']:
            item['value'] = {'bp_systolic': 100, 'bp_diastolic': 60, 'height_cm': 131}.get(item['metric'], item['value'])
        return value

    service.backend.context = context


# 功能：HTTP使用同次提交的当前有效身高，处理顺序不依赖数组先后并保留身高来源。
def test_http_classifies_bp_with_same_submission_height(setup):
    client, service, _, _ = setup
    service.engine, _ = engine([ASK])
    pediatric_backend(service)
    path, _ = start(client)
    body = bp_submission(100, 60)
    height = reading('height_cm', 131, 'cm')
    body['measurements'].append(height)
    response = post(client, path + '/measurements', body)
    assert response.status_code == 200, response.text
    assert response.json()['action'] == 'ask_question'
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    bp_turn = next(t for t in reversed(state['interview_data']['transcript']) if t.get('device') == 'blood_pressure_monitor')
    reference = bp_turn['safety_assessment']['findings'][0]['reference']
    assert reference['category'] == 'below_high_bp_thresholds'
    assert reference['height_measurement_id'] == height['measurement_id']


# 功能：缺少身高时明确提示不可评价，不把儿童血压静默判为正常。
def test_http_missing_height_keeps_review_flag(setup):
    client, service, received, _ = setup
    service.engine, _ = engine([ASK])
    pediatric_backend(service)
    path, _ = start(client)
    response = post(client, path + '/measurements', bp_submission(100, 60))
    assert response.status_code == 200
    deliver_notifications(service)
    assert not received
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    assert service.engine.restore(state).patient_context['height_cm'] == 131


# 功能：前一请求采集的有效身高可恢复使用，低龄婴儿不能套用1岁儿童参考表。
def test_current_height_restored_and_infant_excluded(setup):
    client, service, _, _ = setup
    service.engine, _ = engine([ASK, ASK])
    pediatric_backend(service)
    path, _ = start(client)
    height = reading('height_cm', 131, 'cm')
    assert post(client, path + '/measurements', dict(mearsument_request_id=None, outcome='completed',
                failure_reason=None, measurements=[height])).status_code == 200
    response = post(client, path + '/measurements', bp_submission(100, 60))
    assert response.status_code == 200
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    assert service.engine.restore(state).patient_context['height_cm'] == 131
    result = MeasurementSafetyEngine().assess(device='blood_pressure_monitor',
        measurements={'blood_pressure': '100/60'}, quality_status=None,
        patient_context={'age_days': 100, 'sex': 'M', 'height_cm': 60}, prior_abnormal_counts={})
    assert result.action == SafetyAction.FLAG
    assert result.findings[0].reference['reason'] == 'age_outside_1_to_12_year_table'


# 功能：验证表3绝对上限优先于较高的身高百分位阈值，不把百分位表直接当作最终分界。
@pytest.mark.parametrize('systolic,diastolic,expected', [(120, 70, 'elevated_range'),
                                                       (110, 90, 'stage_2_range')])
def test_absolute_caps_apply(systolic, diastolic, expected):
    result = PediatricBloodPressureReference().classify(
        age_years=12, sex='M', height_cm=165.5, systolic=systolic, diastolic=diastolic)
    assert result['category'] == expected


# 功能：年龄未知时，不用成人阈值替代尚未确定的人群参考。
def test_missing_age_does_not_default_to_adult_bp_thresholds():
    result = MeasurementSafetyEngine().assess(device='blood_pressure_monitor',
        measurements={'blood_pressure': '110/70'}, quality_status=None,
        patient_context={'sex': 'M'}, prior_abnormal_counts={})
    assert result.action == SafetyAction.FLAG
    assert result.findings[0].code == 'bp_age_required'
