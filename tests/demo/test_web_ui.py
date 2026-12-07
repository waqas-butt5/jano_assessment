"""Verify the optional manual web UI and its authentication boundaries."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from core.app.engine import new_id
from demo.demo_engine import DemoEngine
from core.app.storage import Store
from demo.app import create_app
from demo.web_routes import measurement_chat, pre_intake_message
from tests.support.lab import lab


def test_physician_panel_only_shows_final_confirmed_or_urgent_summary(lab):
    from test_api import start, post, message, generate_summary, confirmation
    from core.app.worker import run_once
    ai, _, service = lab
    path, first = start(ai)
    preview = generate_summary(ai, service, path, first['question_id'])
    view = '/testing/api/consultations/'+path.split('/')[-1]+'/transcript'
    assert ai.get(view).json()['physician_summary_text'] is None
    result = post(ai, path+'/summary-confirmations', confirmation(preview))
    assert result.status_code == 202
    assert ai.get(view).json()['physician_summary_text'] == ai.get(path+'/physician_summary').json()['physician_summary_text']

    path, first = start(ai)
    service.engine.on_message = lambda state, body: dict(action='enter_alert',level='L4',
        reason='Urgent workflow test',rule_version='test',requires_immediate_action=True)
    post(ai,path+'/messages',message('Patient reported urgent concern.',first['question_id']))
    run_once(service)
    view = '/testing/api/consultations/'+path.split('/')[-1]+'/transcript'
    urgent=ai.get(view).json()
    assert urgent['status']=='escalated'
    assert 'Subjective' in urgent['physician_summary_text']
    assert ai.get(path+'/physician_summary').status_code == 200


# 功能：验证结构化测量在观察页面呈现为一问一答，而不是裸设备事件。
def test_measurement_chat_is_patient_input():
    question, answer = measurement_chat({
        'systolic_bp': 110, 'diastolic_bp': 70, 'oxygen_saturation': 97
    })
    assert question == 'Please enter the requested measurements: systolic blood pressure, diastolic blood pressure, oxygen saturation.'
    assert answer == 'My blood pressure is 110/70 mmHg, and my oxygen saturation is 97%.'


def test_pre_intake_card_contains_only_registered_basic_context_and_readings():
    event = pre_intake_message({'context': {
        'patient': {'age': 13, 'sex': 'not provided', 'pregnancy_status': 'prefer_not_to_say'},
        'todays_visit': {'visit_type': 'first'},
        'initial_measurements': {'measurements': [
            {'metric': 'temperature_c', 'value': 38.7, 'unit': '°C'},
        ]},
    }})
    assert event['role'] == 'event'
    assert 'Age: 13' in event['text']
    assert 'Sex: Not provided' in event['text']
    assert 'Pregnancy status: Prefer not to say' in event['text']
    assert 'Temperature: 38.7 °C' in event['text']
    assert 'Please enter' not in event['text']


@pytest.mark.parametrize('visit',['follow_up','returning'])
def test_loaded_returning_card_never_labels_visit_as_follow_up(visit):
    state={'context':{'patient':{'age':34,'sex':'M','pregnancy_status':'not_applicable'},
                      'todays_visit':{'visit_type':visit}}}
    event=pre_intake_message(state)
    assert 'Visit type: returning' in event['text']
    assert 'Visit type: follow up' not in event['text']
    assert state['context']['todays_visit']['visit_type']==visit

# 功能：测试：验证 ui_is_opt_in_and_api_helpers_require_authentication 场景的行为和回归结果。
def test_ui_is_opt_in_and_api_helpers_require_authentication(lab, tmp_path):
    ai, _, service = lab
    response = ai.get('/testing')
    assert response.status_code == 200
    assert 'Consultation Test Lab' in response.text
    assert 'Manual conversation' in response.text
    assert 'Case simulation' not in response.text
    assert 'Simulate patient' not in response.text
    assert ai.get('/testing/app.js').status_code == 200
    assert ai.get('/testing/styles.css').status_code == 200
    assert ai.get('/testing/case-simulation.css').status_code == 404
    assert ai.get('/testing/api/cases').status_code == 404
    assert ai.get('/testing/api/simulations/' + new_id()).status_code == 404
    assert ai.get('/testing/api/interview-profiles').json() == [
        {'id': 'current', 'model': 'DemoEngine', 'default': True}
    ]
    response = ai.get('/testing/api/notifications?consultation_id='+new_id(), headers={'Authorization':'Bearer wrong'})
    assert response.status_code == 401
    app = create_app(Store(tmp_path / 'disabled.sqlite3'), service.backend, DemoEngine(), token='test-token',
                     background=False, testing_ui=False)
    with TestClient(app) as disabled:
        assert disabled.get('/testing').status_code == 404


# 功能：测试：验证 ui_helpers_register_context_and_filter_notices 场景的行为和回归结果。
def test_ui_helpers_register_context_and_filter_notices(lab):
    ai, backend, _ = lab
    cid = new_id()
    headers = {'X-Request-ID':new_id(),'Idempotency-Key':new_id()}
    selected = ai.post('/testing/api/consultations/' + cid + '/interview-profile',
                       json={'interview_profile': 'current'}, headers=headers)
    assert selected.status_code == 200
    assert selected.json()['model'] == 'DemoEngine'
    headers = {'X-Request-ID':new_id(),'Idempotency-Key':new_id()}
    response = ai.post('/testing/api/consultations',json={'consultation_id':cid,'age':31,'sex':'M'},headers=headers)
    assert response.status_code == 200
    result = backend.get('/ai/consultations/'+cid+'/context').json()
    assert result['patient']['age'] == 31
    assert result['patient']['sex'] == 'M'
    assert ai.get('/testing/api/notifications?consultation_id='+cid).json() == []


@pytest.mark.parametrize('pregnancy_status', [
    'not_pregnant', 'pregnant', 'not_applicable', 'prefer_not_to_say',
])
def test_manual_pregnancy_selection_reaches_backend_and_ai_context(lab, pregnancy_status):
    from test_api import post
    ai, backend, service = lab
    cid = new_id()
    response = post(ai,'/testing/api/consultations',dict(consultation_id=cid,age=26,sex='F',pregnancy_status=pregnancy_status))
    assert response.status_code == 200, response.text
    assert backend.get(f'/ai/consultations/{cid}/context').json()['patient']['pregnancy_status'] == pregnancy_status
    result = post(ai,'/v1/consultations',dict(consultation_id=cid))
    assert result.status_code == 201, result.text
    with service.store.read() as db:
        state = service.store.load(db,cid)
    assert state['context']['patient']['pregnancy_status'] == pregnancy_status
    shown=ai.get(f'/testing/api/consultations/{cid}/transcript').json()['messages'][0]['text']
    assert pregnancy_status.replace('_',' ').capitalize() in shown


# 功能：验证网页模拟按钮只把目录中的病例交给独立患者进程，并可查询启动状态。


# 功能：验证网页观察接口能重放由 HTTP 自动患者产生的可见问答。
def test_ui_can_observe_existing_http_conversation(lab):
    ai, _, service = lab
    cid = new_id()
    request_headers = {'X-Request-ID': new_id(), 'Idempotency-Key': new_id()}
    ai.post('/testing/api/consultations', json={
        'consultation_id': cid, 'age': 31, 'sex': 'M'
    }, headers=request_headers)
    started = ai.post('/v1/consultations', json={'consultation_id': cid}, headers={
        'X-Request-ID': new_id(), 'Idempotency-Key': new_id()
    }).json()
    first = ai.get('/testing/api/consultations/' + cid + '/transcript')
    assert first.status_code == 200
    assert first.json()['messages'][0]['role'] == 'event'
    assert 'Age: 31' in first.json()['messages'][0]['text']
    assert first.json()['messages'][1:] == [{
        'role': 'ai', 'text': started['question'], 'turn_id': started['question_id']
    }]
    answer = {
        'message_id': new_id(),
        'reply_to_question_id': started['question_id'],
        'text': 'I have had a cough since yesterday.',
        'occurred_at': '2026-11-24T10:00:00+08:00',
    }
    ai.post('/v1/consultations/' + cid + '/messages', json=answer, headers={
        'X-Request-ID': new_id(), 'Idempotency-Key': new_id()
    })
    # Reproduce model mode, where the same opening exists as A0 internally and
    # as the first API-audit question.
    with service.store.transaction() as db:
        state = service.store.load(db, cid)
        state['interview_data'] = {'transcript': [
            {'turn_id': 'A0', 'speaker': 'assistant', 'text': started['question']},
            {'turn_id': 'P1', 'speaker': 'patient', 'text': answer['text']},
            {'turn_id': 'A1', 'speaker': 'assistant', 'text': 'Please enter your blood pressure.'},
            {'turn_id': 'M1', 'speaker': 'device',
             'measurements': {'systolic_bp': 110, 'diastolic_bp': 70}},
            {'turn_id': 'A1', 'speaker': 'assistant',
             'text': 'Thank you. Your blood pressure has been recorded.'},
        ]}
        service.store.save(db, state)
    messages = ai.get('/testing/api/consultations/' + cid + '/transcript').json()['messages']
    assert messages[1:3] == [
        {'role': 'ai', 'text': started['question'], 'turn_id': 'A0-0'},
        {'role': 'patient', 'text': answer['text'], 'turn_id': answer['message_id']},
    ]
    assert sum(item['text'] == started['question'] for item in messages) == 1
    assert any(item['role'] == 'event' and '110' in item['text'] for item in messages)
    assert not any(item['role'] == 'patient' and 'blood pressure' in item['text'] for item in messages)
    assert [item for item in messages if item['text'].startswith('Thank you. Your blood pressure')] == [{
        'role': 'ai', 'text': 'Thank you. Your blood pressure has been recorded.',
        'turn_id': 'A1-4'
    }]


# 功能：验证自动模式把生成进度、总结和患者确认依次作为聊天消息返回。
def test_observed_summary_appears_in_conversation(lab):
    ai, _, service = lab
    cid = new_id()
    headers = {'X-Request-ID': new_id(), 'Idempotency-Key': new_id()}
    ai.post('/testing/api/consultations', json={
        'consultation_id': cid, 'age': 31, 'sex': 'F'
    }, headers=headers)
    ai.post('/v1/consultations', json={'consultation_id': cid}, headers={
        'X-Request-ID': new_id(), 'Idempotency-Key': new_id()
    })
    confirmation_id = new_id()
    with service.store.transaction() as db:
        state = service.store.load(db, cid)
        state['status'] = 'completed'
        state['summary_history'] = [{
            'summary_version': 1,
            'patient_confirmation_text': 'You reported a cough for two days.\n\nPlease check whether this summary is accurate.',
        }]
        state['confirmation'] = {'confirmation_id': confirmation_id, 'decision': 'confirm', 'patient_text': "Yes, that's correct."}
        state['confirmation_response'] = {'message': 'Thank you. Please wait for the clinician to join.'}
        service.store.save(db, state)
    messages = ai.get('/testing/api/consultations/' + cid + '/transcript').json()['messages']
    assert messages[-4:] == [
        {'role': 'event', 'text': 'The consultation summary is being prepared.',
         'turn_id': 'summary-generating-1'},
        {'role': 'ai', 'text': 'You reported a cough for two days.\n\nPlease check whether this summary is accurate.', 'turn_id': 'summary-1'},
        {'role': 'patient', 'text': "Yes, that's correct.",
         'turn_id': 'confirmation-' + confirmation_id},
        {'role': 'ai', 'text': 'Thank you. Please wait for the clinician to join.',
         'turn_id': 'handoff-' + confirmation_id},
    ]


# 功能：验证免验证仅对显式开启的回环连接生效，转发头不能改变连接来源判断。
@pytest.mark.parametrize('host,enabled,allowed', [
    ('127.0.0.1', True, True), ('::1', True, True),
    ('203.0.113.10', True, False), ('127.0.0.1', False, False),
])
def test_local_authentication_scope(lab, tmp_path, monkeypatch, host, enabled, allowed):
    _, _, service = lab
    monkeypatch.setenv('LOCAL_TEST_NO_AUTH', str(enabled).lower())
    app = create_app(Store(tmp_path / 'local.sqlite3'), service.backend, DemoEngine(),
                     token='test-token', background=False, testing_ui=True)
    with TestClient(app, client=(host, 12345)) as client:
        assert client.get('/testing/config').json() == {'authentication_required': not allowed}
        response = client.get('/testing/api/notifications?consultation_id=' + new_id(),
                              headers={'X-Forwarded-For': '127.0.0.1'})
        assert response.status_code == (200 if allowed else 401)
        response = client.get('/v1/consultations/' + new_id() + '/status')
        assert response.status_code == (404 if allowed else 401)
        assert client.get('/testing/config', headers={'Authorization': 'Bearer test-token'}).json() == {
            'authentication_required': not allowed}


# 功能：验证本机无需令牌即可登记和开始问诊，同时继续要求追踪编号及幂等键。
def test_local_no_auth_start_preserves_request_validation(lab, tmp_path, monkeypatch):
    from test_api import assert_idempotent_reply
    _, _, service = lab
    monkeypatch.setenv('LOCAL_TEST_NO_AUTH', 'true')
    app = create_app(Store(tmp_path / 'local.sqlite3'), service.backend, DemoEngine(),
                     token='test-token', background=False, testing_ui=True)
    with TestClient(app, client=('127.0.0.1', 12345)) as client:
        cid = new_id()
        body = {'consultation_id': cid, 'age': 31, 'sex': 'M'}
        assert client.post('/testing/api/consultations', json=body).status_code == 422
        headers = {'X-Request-ID': new_id(), 'Idempotency-Key': new_id()}
        assert client.post('/testing/api/consultations', json=body, headers=headers).status_code == 200
        assert client.post('/v1/consultations', json={'consultation_id': cid},
                           headers={'X-Request-ID': new_id()}).status_code == 422
        headers = {'X-Request-ID': new_id(), 'Idempotency-Key': new_id()}
        first = client.post('/v1/consultations', json={'consultation_id': cid}, headers=headers)
        assert first.status_code == 201
        repeated = client.post('/v1/consultations', json={'consultation_id': cid}, headers=headers)
        assert_idempotent_reply(first, repeated)
        assert first.headers['X-Request-ID'] == headers['X-Request-ID']


# 功能：验证显式指定的本机局域网地址可以免令牌，其他来源不能通过转发头绕过认证。
def test_configured_machine_ip_can_skip_token(lab, tmp_path, monkeypatch):
    _, _, service = lab
    monkeypatch.setenv('LOCAL_TEST_NO_AUTH', 'true')
    monkeypatch.setenv('LOCAL_TEST_NO_AUTH_HOSTS', '["127.0.0.1", "10.15.49.145"]')
    app = create_app(Store(tmp_path / 'lan.sqlite3'), service.backend, DemoEngine(),
                     token='test-token', background=False, testing_ui=True)
    with TestClient(app, client=('10.15.49.145', 12345)) as client:
        assert client.get('/testing/config').json()['authentication_required'] is False
        assert client.get('/testing/api/notifications?consultation_id=' + new_id()).status_code == 200
    with TestClient(app, client=('10.15.49.146', 12345)) as client:
        assert client.get('/testing/config').json()['authentication_required'] is True
        assert client.get('/testing/api/notifications?consultation_id=' + new_id(),
                          headers={'X-Forwarded-For': '10.15.49.145'}).status_code == 401


# 功能：加载人工会话时重建服务端状态，只有仍存在的自动患者进程才进入只读模式。
def test_load_consultation_restores_manual_mode_and_actual_question_id():
    script = (Path(__file__).resolve().parents[2] / 'demo/web/app.js').read_text(encoding='utf-8')
    load_block = script.split('async function loadConsultation(id) {', 1)[1].split(
        '\n}', 1
    )[0]
    assert 'state = freshState();' in load_block
    assert 'syncSimulationStatus' not in script
    assert 'loadConsultation(observedId)' in script
    assert 'await syncConversation(id);' in load_block
    assert 'state.questionId = transcript.current_question_id || null;' in script
    load_handler = script.split("$('load').addEventListener('click',() => {", 1)[1].split(
        '\n});', 1
    )[0]
    assert load_handler.index("const id = $('consultation-id').value.trim();") < load_handler.index(
        'operate(async () => {'
    )


# 功能：患者消息先显示再等待接口，接口成功后不得重复追加同一条消息。
def test_answer_is_displayed_optimistically_before_waiting_for_ai():
    script = (Path(__file__).resolve().parents[2] / 'demo/web/app.js').read_text(encoding='utf-8')
    submit_block = script.split("$('answer-form').addEventListener('submit'", 1)[1].split(
        "// 功能：提供键盘快捷提交操作。", 1
    )[0]
    assert submit_block.index("addMessage('patient',text);") < submit_block.index(
        "await api('POST'"
    )
    assert 'displayedPatientMessageIds.includes(body.message_id)' in script


def test_removed_automation_routes_cannot_start_processes(lab):
    from test_api import post
    ai, _, _ = lab
    cid = new_id()
    assert post(ai,'/testing/api/simulations',{}).status_code == 404
    assert post(ai,f'/testing/api/simulations/{cid}/control',{'action':'pause'}).status_code == 404
    assert ai.get(f'/testing/api/consultations/{cid}/evaluation-state').status_code == 404
    script=ai.get('/testing/app.js').text
    assert '/testing/api/simulations' not in script
    assert '/testing/api/cases' not in script
    assert 'showSelectedCase' not in script


def test_manual_reconnect_preserves_question_and_summary_confirmation(lab):
    from test_api import start, post, message, confirmation
    from core.app.worker import run_once
    ai, _, service = lab
    path, first = start(ai)
    view='/testing/api/consultations/'+first['consultation_id']+'/transcript'
    loaded=ai.get(view).json()
    assert loaded['current_question_id'] == first['question_id']
    reply=post(ai,path+'/messages',message('Cough since yesterday.',loaded['current_question_id']))
    assert reply.status_code == 200
    loaded=ai.get(view).json()
    assert loaded['current_question_id'] == reply.json()['question_id']
    assert post(ai,path+'/messages',message('/summary',loaded['current_question_id'])).status_code == 200
    run_once(service)
    with service.store.read() as db:
        preview=service.store.load(db,first['consultation_id'])['summary_history'][-1]
    assert post(ai,path+'/summary-confirmations',confirmation(preview)).status_code == 202
    assert ai.get(path+'/physician_summary').status_code == 200

