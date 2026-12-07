"""Verify immediate escalation and independent durable S/O handoff generation."""
from copy import deepcopy
from threading import Event, Thread

import pytest

from core.app.contract import APIError, validate
from core.app.service import ConsultationService
from core.app.worker import deliver_notifications
from test_api import assert_idempotent_reply, setup, start, post, message, confirmation
from test_interview_engine import engine


# 功能：提供确定等级的引擎动作，隔离测试升级流程而不假定临床阈值已完成。
def trigger(client, service, level):
    path, first = start(client)
    service.engine.on_message = lambda state, body: dict(
        action='enter_alert', level=level, reason='Escalation workflow test.',
        rule_version='test-rule', requires_immediate_action=level == 'L4')
    body = message('Patient-reported concern.', first['question_id'])
    response = post(client, path + '/messages', body, key='escalation-test-key')
    assert response.status_code == 200, response.text
    return path, first, body, response


# 功能：验证两个等级都立即警报，慢总结期间停止采集，完成后不进入患者确认阶段。
@pytest.mark.parametrize('level', ['L3', 'L4'])
def test_alert_does_not_wait_for_handoff_summary(setup, level):
    client, service, received, _ = setup
    entered, release = Event(), Event()
    original = service.engine.summary

    # 功能：阻塞总结以证明独立警报和状态查询不等待模型完成。
    def slow_summary(state):
        entered.set()
        assert release.wait(5)
        return original(state)

    service.engine.summary = slow_summary
    path, _, body, response = trigger(client, service, level)
    worker = Thread(target=service.generate_summaries)
    worker.start()
    try:
        assert entered.wait(5)
        service.generate_summaries()  # A concurrent scan must not duplicate this task.
        deliver_notifications(service)
        assert len(received) == 1
        alert = received[0][1]
        assert alert['level'] == level
        assert alert['requires_immediate_action'] == (level == 'L4')
        assert client.get(path + '/status').json()['status'] == 'escalated'
        assert post(client, path + '/messages', message('More routine history.')).status_code == 409
        assert post(client, path + '/close', {'reason': 'patient_exit'}).status_code == 409
        replay = post(client, path + '/messages', body, key='escalation-test-key')
        assert_idempotent_reply(response, replay)
    finally:
        release.set()
        worker.join(5)
    assert not worker.is_alive()
    deliver_notifications(service)
    assert len(received) == 2
    handoff = received[1][1]
    validate('PhysicianSummaryNotice', handoff)
    assert handoff['telemetry']['request_id'] == response.headers['X-Request-ID']
    assert handoff['telemetry']['operation_id'] != response.json()['telemetry']['operation_id']
    assert 'status' not in handoff
    assert handoff['completion_reason'] == 'safety_escalation'
    assert handoff['confirmation_status'] == 'not_required'
    assert handoff['confirmed_at'] is None
    assert 'physician_summary' not in handoff['content']
    with service.store.read() as db:
        saved = service.store.load(db, path.split('/')[-1])
    assert 'Subjective' in saved['physician_summary_package']['physician_summary_text']
    assert client.get(path + '/physician_summary').status_code == 200
    assert handoff['content']['safety_handoff']['alert_id'] == alert['alert_id']
    assert handoff['sequence'] > alert['sequence']
    assert handoff['content']['facts'][0]['source_refs'][0]['source_id'] == body['message_id']
    assert 'assessment' not in handoff['content'] and 'plan' not in handoff['content']
    assert post(client, path + '/summary-confirmations', confirmation(handoff)).status_code == 409
    snapshot = client.get(path + '/status').json()
    assert snapshot['status'] == 'escalated'
    assert snapshot['latest_summary_version'] == 1
    service.generate_summaries()
    deliver_notifications(service)
    assert len(received) == 2


# 功能：验证总结失败不影响警报，服务重建后仍可重试且不重复创建警报。
def test_failed_summary_retries_after_service_restart(setup):
    client, service, received, failures = setup
    original = service.engine.summary
    path, _, _, _ = trigger(client, service, 'L3')

    # 功能：模拟模型不可用，任务必须保持待处理而非解除升级状态。
    def fail_summary(state):
        raise RuntimeError('Model unavailable in test.')

    service.engine.summary = fail_summary
    failures.append(True)
    deliver_notifications(service)
    alert_id = received[0][1]['alert_id']
    service.generate_summaries()
    with service.store.transaction() as db:
        state = service.store.load(db, path.split('/')[-1])
        assert state['status'] == 'escalated'
        assert state['escalation_summary_status'] == 'pending'
        db.execute('UPDATE outbox SET next_attempt=0')
    service.engine.summary = original
    restarted = ConsultationService(service.store, service.backend, service.engine)
    deliver_notifications(restarted)
    restarted.generate_summaries()
    deliver_notifications(restarted)
    assert received[1][1]['alert_id'] == alert_id
    assert [item[0].split('/')[-1] for item in received] == ['alerts', 'alerts', 'physician_summary']
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
        assert state['escalation_summary_status'] == 'completed'
        assert state['status'] == 'escalated'
        assert len(state['summary_history']) == 1


# 功能：验证真实问答适配器在规则触发后只生成事实总结，不调用内部诊断或重新提问。
def test_real_engine_l4_summary_retains_escalated_phase(setup):
    client, service, received, _ = setup
    service.engine, llm = engine([])
    path, first = start(client)
    response = post(client, path + '/messages', message('I have severe chest pain.', first['question_id']))
    assert response.json()['status'] == 'escalated'
    assert not llm.calls
    deliver_notifications(service)
    service.generate_summaries()
    deliver_notifications(service)
    assert [item[0] for item in llm.calls] == ['BaselineSummaryOutput']
    assert len(received) == 2
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    assert state['interview_data']['phase'] == 'escalated'
    assert state['status'] == 'escalated'
    assert state['summary_history'][-1]['content']['safety_handoff']['level'] == 'L4'
    handoff = received[-1][1]
    for field, value in [('status', 'summary_pending_confirmation'),
                         ('confirmation_status', 'pending_confirmation'),
                         ('confirmed_at', handoff['generated_at'])]:
        invalid = deepcopy(handoff)
        invalid[field] = value
        with pytest.raises(APIError):
            validate('PhysicianSummaryNotice', invalid)
