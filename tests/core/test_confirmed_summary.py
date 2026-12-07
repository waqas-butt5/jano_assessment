"""Confirmed physician summary reads use the exact persisted confirmation revision."""
from copy import deepcopy

from core.app.contract import validate
from core.app.engine import new_id
from core.app.physician_summary import build_physician_summary_text
from core.app.worker import run_once
from test_api import setup, start, post, message, generate_summary, confirmation


# 功能：确认前不能读取交付摘要，确认后重复查询返回同一内容且不增加通知编号。
def test_summary_requires_confirmation_and_is_read_only(setup):
    client, service, _, _ = setup
    path, first = start(client)
    assert client.get(path + '/physician_summary').json()['error']['code'] == 'SUMMARY_NOT_CONFIRMED'
    answer = post(client, path + '/messages', message('Cough for three days.', first['question_id'])).json()
    preview = generate_summary(client, service, path, answer['question_id'])
    assert client.get(path + '/physician_summary').status_code == 409
    body = confirmation(preview)
    assert post(client, path + '/summary-confirmations', body).status_code == 202
    before = client.get(path + '/status').json()
    result = client.get(path + '/physician_summary')
    assert result.status_code == 200
    value = result.json()
    validate('ConfirmedSummary', value)
    assert value['content'] == preview['content']
    assert value['summary_version'] == body['summary_version']
    assert value['confirmed_at'] == body['occurred_at']
    assert value['confirmation_status'] == 'confirmed'
    assert 'Cough for three days.' in value['physician_summary_text']
    assert client.get(path + '/physician_summary').json() == value
    assert client.get(path + '/status').json() == before
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    assert state['summary_history'][0]['confirmation_status'] == 'pending_confirmation'
    client.headers.pop('Authorization')
    assert client.get(path + '/physician_summary').status_code == 401


# 功能：修改中的旧预览不能交付，确认新版后返回新版，并按确认记录选择而非取历史最后一项。
def test_summary_uses_confirmed_revision_after_correction(setup):
    client, service, _, _ = setup
    path, first = start(client)
    answer = post(client, path + '/messages', message('Cough for three days.', first['question_id'])).json()
    preview = generate_summary(client, service, path, answer['question_id'])
    post(client, path + '/summary-confirmations', confirmation(preview, 'request_changes'))
    assert client.get(path + '/physician_summary').status_code == 409
    run_once(service)
    with service.store.read() as db:
        latest = service.store.load(db, first['consultation_id'])['summary_history'][-1]
    post(client, path + '/summary-confirmations', confirmation(latest))
    with service.store.transaction() as db:
        state = service.store.load(db, first['consultation_id'])
        unrelated = deepcopy(latest)
        unrelated['summary_version'] += 1
        state['summary_history'].append(unrelated)
        service.store.save(db, state)
    result = client.get(path + '/physician_summary').json()
    assert result['summary_version'] == 2
    assert result['content'] == latest['content']
    assert 'five days' in result['physician_summary_text']


# 功能：不存在的咨询与非法编号按标准错误返回。
def test_summary_missing_consultation_and_invalid_id(setup):
    client, _, _, _ = setup
    assert client.get('/v1/consultations/' + new_id() + '/physician_summary').status_code == 404
    assert client.get('/v1/consultations/invalid/physician_summary').status_code == 422


# 功能：拼接保留原值、复测和质量信息，不把未知风险或缺失测量解释为正常。
def test_physician_text_preserves_measurement_and_unknowns():
    content = dict(subjective={'chief_complaint': [{'text': 'Chest discomfort.', 'fact_ids': []}]},
                   objective=[dict(metric='spo2', value=95, unit='%', measured_at='2026-11-30T08:00:00Z',
                                   source='device', quality='suspect', device_id='oximeter',
                                   repeat_of_measurement_id='original-reading')],
                   safety_handoff=dict(level=None, requires_immediate_action=False, rationale=None),
                   outstanding_questions=['Cause not established.'])
    text = build_physician_summary_text(content)
    for fragment in ['Chest discomfort.', '95%', 'suspect', 'repeat reading', 'not established', 'Cause not established.']:
        assert fragment in text
    assert 'original-reading' not in text
    assert content['objective'][0]['repeat_of_measurement_id'] == 'original-reading'
    assert '\n' in text
    assert [line for line in text.splitlines() if line.startswith('## ')] == [
        '## Patient profile', '## Subjective', '## Objective', '## Safety and handoff metadata']


# 功能：升级会话不可伪装成病人已确认，已确认但丢失摘要时明确返回依赖错误。
def test_summary_rejects_escalation_and_missing_revision(setup):
    client, service, _, _ = setup
    path, first = start(client)
    answer = post(client, path + '/messages', message('Cough for three days.', first['question_id'])).json()
    preview = generate_summary(client, service, path, answer['question_id'])
    with service.store.transaction() as db:
        state = service.store.load(db, first['consultation_id'])
        state['status'] = 'escalated'
        service.store.save(db, state)
    result = client.get(path + '/physician_summary')
    assert result.status_code == 409
    assert result.json()['error']['code'] == 'SUMMARY_NOT_READY'
    with service.store.transaction() as db:
        state = service.store.load(db, first['consultation_id'])
        state['status'] = 'summary_pending_confirmation'
        service.store.save(db, state)
    post(client, path + '/summary-confirmations', confirmation(preview))
    with service.store.transaction() as db:
        state = service.store.load(db, first['consultation_id'])
        state['summary_history'] = []
        service.store.save(db, state)
    result = client.get(path + '/physician_summary')
    assert result.status_code == 503
    assert result.json()['error']['code'] == 'SUMMARY_UNAVAILABLE'


# 功能：不确定或否认状态必须出现在医生文字中，且不把已替代事实重新加入。
def test_physician_text_retains_fact_status_and_excludes_history_only_facts():
    content = dict(subjective={'allergies': [{'text': 'Penicillin allergy.', 'fact_ids': ['current']}]},
                   objective=[], safety_handoff=dict(level=None, requires_immediate_action=False),
                   outstanding_questions=[], facts=[dict(fact_id='current', status='unknown'),
                                                     dict(fact_id='old', status='reported', value='Old unsupported wording.')])
    text = build_physician_summary_text(content)
    assert 'Unverified:' in text
    assert 'Old unsupported wording.' not in text
