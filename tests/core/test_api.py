import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from core.app.backend import BackendClient
from core.app.contract import validate
from core.app.engine import new_id
from demo.demo_engine import DemoEngine
from core.app.main import create_app
from core.app.service import now
from core.app.storage import Store
from core.app.worker import run_once
from demo.mock_backend import context
from tests.support.context import complete_context


# 功能：构造或执行 setup 测试辅助步骤，供相邻断言复用。
@pytest.fixture
def setup(tmp_path):
    received = []
    failures = []

    # 功能：构造或执行 respond 测试辅助步骤，供相邻断言复用。
    def respond(request):
        if request.method == 'GET':
            consultation_id = request.url.path.split('/')[3]
            return httpx.Response(200, json=complete_context(context(consultation_id)))
        payload = json.loads(request.content)
        received.append((request.url.path, payload, dict(request.headers)))
        if failures:
            failures.pop()
            return httpx.Response(503)
        receipt = {'event_id': payload.get('event_id', payload.get('alert_id')), 'received': True}
        if not request.url.path.endswith('/close'):
            receipt['received_at'] = now()
        return httpx.Response(202, json=receipt)

    store = Store(tmp_path / 'test.sqlite3')
    backend = BackendClient('https://backend.test', 'backend-token', httpx.MockTransport(respond))
    app = create_app(store, backend, DemoEngine(), token='test-token', background=False)
    with TestClient(app) as client:
        client.headers['Authorization'] = 'Bearer test-token'
        yield client, app.state.service, received, failures


# 功能：为演示请求生成追踪和幂等标识，提交后检查响应是否成功。
def post(client, path, body, key=None):
    return client.post(path, json=body, headers={'X-Request-ID': new_id(), 'Idempotency-Key': key or new_id()})


# 功能：创建本次问诊，准备背景和首问，后续轮次继续使用同一问诊编号。
def start(client):
    consultation_id = new_id()
    response = post(client, '/v1/consultations', {'consultation_id': consultation_id})
    assert response.status_code == 201, response.text
    return '/v1/consultations/' + consultation_id, response.json()


# 功能：校验患者回答及当前问题关联，追加输入后调用问诊引擎。
def message(text, question_id=None):
    return dict(message_id=new_id(), reply_to_question_id=question_id, text=text, occurred_at=now())


# 功能：独占当前总结任务，在事务外生成内容，并在状态未变化时发布新版本。
def generate_summary(client, service, path, question_id):
    response = post(client, path + '/messages', message('/summary', question_id))
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'summary_generating'
    run_once(service)
    with service.store.transaction() as db:
        state = service.store.load(db, path.split('/')[-1])
    return state['summary_history'][-1]


# 功能：接收总结确认请求，校验字段后交给统一业务执行入口。
def confirmation(preview, decision='confirm'):
    text = "Yes, that's correct." if decision == 'confirm' else 'The symptoms have lasted five days.'
    return dict(message_id=new_id(), summary_id=preview['summary_id'], summary_version=preview['summary_version'],
                text=text, occurred_at=now())


# 功能：测试：验证 full_summary_revision_flow 场景的行为和回归结果。
def test_full_summary_revision_flow(setup):
    client, service, received, _ = setup
    path, first = start(client)
    response = post(client, path + '/messages', message('Cough for three days.', first['question_id']))
    assert response.status_code == 200
    preview = generate_summary(client, service, path, response.json()['question_id'])
    validate('PatientSummaryPreview', received[-1][1])
    assert preview['content']['facts'][0]['source_refs'][0]['kind'] == 'patient_message'
    response = post(client, path + '/summary-confirmations', confirmation(preview, 'request_changes'))
    assert response.status_code == 202
    assert response.json()['status'] == 'summary_revising'
    run_once(service)
    assert post(client, path + '/summary-confirmations', confirmation(preview)).status_code == 409
    with service.store.read() as db:
        latest = service.store.load(db, path.split('/')[-1])['summary_history'][-1]
    assert latest['summary_id'] == preview['summary_id']
    assert latest['summary_version'] == 2
    assert latest['sequence'] == 2
    assert latest['content']['facts'][-1]['source_refs'][0]['kind'] == 'patient_correction'
    response = post(client, path + '/summary-confirmations', confirmation(latest))
    assert response.status_code == 202
    assert response.json()['status'] == 'completed'
    assert client.get(path + '/status').json()['last_event_sequence'] == 3
    assert post(client, path + '/close', {'reason': 'patient_exit'}).status_code == 409


# 功能：校验幂等重放保留业务响应，同时返回本次耗时及空模型用量。
def assert_idempotent_reply(original, replay):
    original_body = original.json()
    replay_body = replay.json()
    original_metrics = original_body.pop('telemetry')
    replay_metrics = replay_body.pop('telemetry')
    assert replay_body == original_body
    validate('RuntimeTelemetry', replay_metrics)
    assert original_metrics['idempotency_replay'] is False
    assert replay_metrics['idempotency_replay'] is True
    assert replay_metrics['request_id'] == replay.headers['X-Request-ID']
    assert replay_metrics['model_used'] is False
    assert replay_metrics['model_calls'] == []
    assert replay_metrics['operation_id'] != original_metrics['operation_id']


# 功能：测试：验证 idempotency_replay_and_conflict 场景的行为和回归结果。
def test_idempotency_replay_and_conflict(setup):
    client, _, _, _ = setup
    body = {'consultation_id': new_id()}
    key = new_id()
    first = post(client, '/v1/consultations', body, key)
    again = post(client, '/v1/consultations', body, key)
    assert first.status_code == again.status_code == 201
    assert_idempotent_reply(first, again)
    conflict = post(client, '/v1/consultations', {'consultation_id': new_id()}, key)
    assert conflict.status_code == 409
    path = '/v1/consultations/' + body['consultation_id']
    payload = message('Additional information.', first.json()['question_id'])
    key = new_id()
    response = post(client, path + '/messages', payload, key)
    assert_idempotent_reply(response, post(client, path + '/messages', payload, key))
    assert post(client, path + '/messages', payload).status_code == 409


# 功能：构造或执行 reading 测试辅助步骤，供相邻断言复用。
def reading(metric, value, unit, previous=None):
    return dict(measurement_id=new_id(), metric=metric, value=value, unit=unit, measured_at=now(),
                device_id=None, repeat_of_measurement_id=previous, source='manual')


# 功能：测试：验证 measurement_flow_and_validation 场景的行为和回归结果。
def test_measurement_flow_and_validation(setup):
    client, service, received, _ = setup
    path, first = start(client)
    task = post(client, path + '/messages', message('/measure', first['question_id'])).json()
    assert task['status'] == 'waiting_measurement'
    assert task['repeat_of_request_id'] is None
    body = dict(mearsument_request_id=task['mearsument_request_id'], outcome='completed', failure_reason=None,
                measurements=[reading('bp_systolic', 120, 'mmHg'), reading('bp_diastolic', 80, 'mmHg')])
    body['measurements'][0]['unit'] = 'kg'
    assert post(client, path + '/measurements', body).status_code == 422
    body['measurements'][0]['unit'] = 'mmHg'
    body['measurements'][0]['quality'] = 'valid'
    assert post(client, path + '/measurements', body).status_code == 422
    del body['measurements'][0]['quality']
    response = post(client, path + '/measurements', body)
    assert response.status_code == 200, response.text
    preview = generate_summary(client, service, path, response.json()['question_id'])
    assert preview['content']['objective'][-2]['value'] == 120
    assert preview['content']['objective'][0]['quality'] == 'unknown'
    assert preview['content']['objective'][0]['source'] == 'manual'


# 功能：测试：验证 failed_measurements_and_unrequested_upload 场景的行为和回归结果。
def test_failed_measurements_and_unrequested_upload(setup):
    client, _, _, _ = setup
    path, first = start(client)
    task = post(client, path + '/messages', message('/measure', first['question_id'])).json()
    body = dict(mearsument_request_id=task['mearsument_request_id'], outcome='declined', failure_reason='The patient declined.', measurements=[])
    assert post(client, path + '/measurements', body).status_code == 200
    body = dict(mearsument_request_id=None, outcome='completed', failure_reason=None,
                measurements=[reading('temperature_c', 36.5, '°C')])
    assert post(client, path + '/measurements', body).status_code == 200


# 功能：测试：验证 alert_durable_retry_retains_sequence 场景的行为和回归结果。
def test_alert_durable_retry_retains_sequence(setup):
    client, service, received, failures = setup
    path, first = start(client)
    failures.append(True)
    response = post(client, path + '/messages', message('/alert', first['question_id']))
    assert response.status_code == 200
    assert response.json()['status'] == 'escalated'
    assert client.get(path + '/status').json()['last_event_sequence'] == 1
    run_once(service)
    with service.store.transaction() as db:
        row = db.execute('SELECT * FROM outbox').fetchone()
        assert row['delivered'] == 0
        db.execute('UPDATE outbox SET next_attempt=0')
    run_once(service)
    alerts = [item for item in received if item[0].endswith('/alerts')]
    assert alerts[0][1] == alerts[1][1]
    assert alerts[0][1]['alert_id'] == response.json()['alert_id']
    assert alerts[1][2]['idempotency-key'] == response.json()['alert_id']
    with service.store.read() as db:
        assert db.execute('SELECT delivered FROM outbox').fetchone()['delivered'] == 1
    assert client.get(path + '/status').json()['last_event_sequence'] == 2


# 功能：测试：验证 auth_headers_and_close 场景的行为和回归结果。
def test_auth_headers_and_close(setup):
    client, _, _, _ = setup
    assert client.post('/v1/consultations', json={}, headers={'Authorization': 'Bearer bad'}).status_code == 401
    assert client.post('/v1/consultations', json={}).status_code == 422
    path, _ = start(client)
    key = new_id()
    result = post(client, path + '/close', {'reason': 'consent_withdrawn'}, key)
    assert result.status_code == 200
    closed = result.json()
    assert closed.pop('telemetry')['model_used'] is False
    assert closed == {'action': 'close_conversation', 'status': 'cancelled'}
    assert_idempotent_reply(result, post(client, path + '/close', {'reason': 'consent_withdrawn'}, key))
    assert post(client, path + '/messages', message('Additional information.')).status_code == 409
    assert 'action' not in client.get(path + '/status').json()


# 功能：测试：验证 invalid_message_fields 场景的行为和回归结果。
@pytest.mark.parametrize('change', ['timezone', 'uuid', 'unknown', 'empty'])
def test_invalid_message_fields(setup, change):
    client, _, _, _ = setup
    path, _ = start(client)
    body = message('A valid patient answer.')
    if change == 'timezone':
        body['occurred_at'] = '2026-11-18T10:00:00'
    elif change == 'uuid':
        body['message_id'] = new_id().upper()
    elif change == 'unknown':
        body['patient_name'] = 'forbidden'
    else:
        body['text'] = '   '
    result = post(client, path + '/messages', body)
    assert result.status_code == 422
    assert result.json()['error']['retryable'] is False


# 功能：测试：验证 persistence_and_concurrent_idempotency 场景的行为和回归结果。
def test_persistence_and_concurrent_idempotency(setup):
    client, service, _, _ = setup
    body = {'consultation_id': new_id()}
    key = new_id()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: post(client, '/v1/consultations', body, key), range(2)))
    assert results[0].status_code == results[1].status_code == 201
    original, replay = sorted(results, key=lambda item: item.json()['telemetry']['idempotency_replay'])
    assert_idempotent_reply(original, replay)
    reopened = Store(service.store.path)
    with reopened.transaction() as db:
        state = reopened.load(db, body['consultation_id'])
        assert state['current_question_id'] == results[0].json()['question_id']


# 功能：测试：验证 stop_and_status_notices 场景的行为和回归结果。
def test_stop_and_status_notices(setup):
    client, service, received, _ = setup
    path, _ = start(client)
    with service.store.transaction() as db:
        state = service.require_state(db, path.split('/')[-1])
        service.notify_status(db, state, 'inactivity_timeout', now(), 'API demo reminder only.')
        service.stop_by_ai(db, state, 'no_valid_response', 'API demo stop only.')
    run_once(service)
    assert [item[1]['sequence'] for item in received] == [1, 2]
    assert client.get(path + '/status').json()['status'] == 'cancelled'


# 功能：测试：验证 context_failure_rolls_back 场景的行为和回归结果。
def test_context_failure_rolls_back(tmp_path):
    # 功能：构造或执行 unavailable 测试辅助步骤，供相邻断言复用。
    def unavailable(request):
        return httpx.Response(503)
    store = Store(tmp_path / 'failure.sqlite3')
    backend = BackendClient('https://backend.test', 'token', httpx.MockTransport(unavailable))
    app = create_app(store, backend, DemoEngine(), token='test-token', background=False)
    with TestClient(app) as client:
        client.headers['Authorization'] = 'Bearer test-token'
        consultation_id = new_id()
        response = post(client, '/v1/consultations', {'consultation_id': consultation_id})
        assert response.status_code == 503
        assert client.get('/v1/consultations/' + consultation_id + '/status').status_code == 404


# 功能：测试：验证 repeat_measurement_branch 场景的行为和回归结果。
def test_repeat_measurement_branch(setup):
    client, service, _, _ = setup

    class RepeatEngine(DemoEngine):
        # 功能：按设备分组检查测量质量与风险，优先处理危急结果，再决定复测或继续问诊。
        def on_measurements(self, state, submission):
            if len(state['submissions']) == 2:
                return {'action': 'request_measurement', 'metrics': ['bp_systolic', 'bp_diastolic'],
                        'reason': 'Test repeat-measurement association.', 'repeat_of_request_id': submission['mearsument_request_id']}
            return super().on_measurements(state, submission)

    service.engine = RepeatEngine()
    path, first = start(client)
    task = post(client, path + '/messages', message('/measure', first['question_id'])).json()
    originals = [reading('bp_systolic', 120, 'mmHg'), reading('bp_diastolic', 80, 'mmHg')]
    body = dict(mearsument_request_id=task['mearsument_request_id'], outcome='completed', failure_reason=None, measurements=originals)
    repeat = post(client, path + '/measurements', body)
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()['repeat_of_request_id'] == task['mearsument_request_id']
    assert repeat.json()['mearsument_request_id'] != task['mearsument_request_id']
    readings = [reading(item['metric'], item['value'], item['unit'], item['measurement_id']) for item in originals]
    body = dict(mearsument_request_id=repeat.json()['mearsument_request_id'], outcome='completed', failure_reason=None, measurements=readings)
    result = post(client, path + '/measurements', body)
    assert result.status_code == 200, result.text
    with service.store.transaction() as db:
        state = service.store.load(db, path.split('/')[-1])
        assert len(state['measurements']) == 11


# 功能：测试：验证 openapi_and_invalid_json 场景的行为和回归结果。
def test_openapi_and_invalid_json(setup):
    client, _, _, _ = setup
    spec = client.get('/openapi.json').json()
    assert len(spec['paths']) == 7
    assert '/v1/consultations/{consultation_id}/summary-confirmations' in spec['paths']
    assert 'get' in spec['paths']['/v1/consultations/{consultation_id}/physician_summary']
    assert spec['components']['schemas']['Error']['properties']['error']['properties']['details']['type'] == 'object'
    response = client.post('/v1/consultations', content='{bad json',
                           headers={'X-Request-ID': new_id(), 'Idempotency-Key': new_id()})
    assert response.status_code == 422
