"""Use the actual profile-routing entry point for hidden output regressions."""
from copy import deepcopy
import json
import time
import pytest
from types import SimpleNamespace

from fastapi.testclient import TestClient

from core.app.engine import new_id
from core.app.internal_differentials import generate_pending_snapshots
from core.app.worker import run_once
from demo.selectable_engine import SelectableInterviewEngine
from demo.app import create_app
from test_api import setup, post, message
from test_interview_engine import engine, ASK, SUMMARY


def router_for_tests():
    router = object.__new__(SelectableInterviewEngine)
    first, llm1 = engine([deepcopy(ASK) for _ in range(100)])
    second, llm2 = engine([deepcopy(ASK) for _ in range(100)])
    first.settings.llm_model = 'test-glm'
    second.settings.llm_model = 'test-qwen'
    router.engines = {'glm-flashx': first, 'qwen-flash': second}
    router.default_profile = 'glm-flashx'
    router.consultation_profiles = {}
    return router, llm1, llm2


@pytest.mark.skip(reason='Hidden diagnosis generation temporarily disabled for delivery.')
def test_http_routed_periodic_and_final_outputs_keep_selected_model_after_restart(setup):
    client, service, received, _ = setup
    service.internal_differential_mode = 'every_5_turns'
    router, glm, qwen = router_for_tests()
    service.engine = router
    cid = new_id()
    router.select_profile(cid, 'qwen-flash')
    path = '/v1/consultations/' + cid
    result = post(client, '/v1/consultations', dict(consultation_id=cid)).json()
    for i in range(5):
        response = post(client, path + '/messages', message('Cough detail ' + str(i), result['question_id']))
        assert response.status_code == 200, response.text
        result = response.json()
    with service.store.read() as db:
        job = db.execute('SELECT * FROM internal_differential_snapshots WHERE consultation_id=?', (cid,)).fetchone()
        state = service.store.load(db, cid)
    assert job is not None and job['status'] == 'pending'
    assert state['interview_profile'] == 'qwen-flash'
    assert json.loads(job['input_json'])['model'] == 'test-qwen'
    # Clear process-local model selection as on restart; default is GLM, but
    # neither the saved conversation nor its queued task may switch to GLM.
    restarted = object.__new__(SelectableInterviewEngine)
    restarted.engines = router.engines
    restarted.default_profile = 'glm-flashx'
    restarted.consultation_profiles = {}
    service.engine = restarted
    generate_pending_snapshots(service)
    with service.store.read() as db:
        job = db.execute('SELECT * FROM internal_differential_snapshots WHERE consultation_id=?', (cid,)).fetchone()
    assert job['status'] == 'completed'
    assert json.loads(job['result_json'])['model'] == 'test-qwen'
    assert not glm.calls
    assert any(name == 'InternalDifferentialOutput' for name, _ in qwen.calls)
    qwen.decisions = [deepcopy(SUMMARY)]
    response = post(client, path + '/messages', message('No other concern.', result['question_id']))
    assert response.json()['status'] == 'summary_generating'
    run_once(service)
    with service.store.read() as db:
        state = service.store.load(db, cid)
    assert state['internal_differential']['status'] == 'generated'
    assert state['internal_differential']['model'] == 'test-qwen'
    assert 'Condition Alpha' not in json.dumps(received)
    assert not glm.calls


def test_profile_router_forwards_natural_summary_review_to_selected_model():
    router, _, _ = router_for_tests()
    state = dict(consultation_id=new_id(), interview_profile='qwen-flash')
    seen = []
    def review(saved, text):
        seen.append((saved['consultation_id'], text))
        return SimpleNamespace(decision='confirm')
    router.engines['qwen-flash'].interpret_summary_reply = review
    assert router.interpret_summary_reply(state, 'Yes, correct.').decision == 'confirm'
    assert seen == [(state['consultation_id'], 'Yes, correct.')]


def test_delivery_generates_no_hidden_diagnosis_during_or_after_consultation(setup):
    client, service, _, _ = setup
    from core.app.config import ServiceSettings
    assert ServiceSettings.model_fields['internal_differential_mode'].default == 'disabled'
    service.internal_differential_mode = 'disabled'
    router, glm, qwen = router_for_tests()
    service.engine = router
    cid = new_id()
    router.select_profile(cid, 'qwen-flash')
    path = '/v1/consultations/' + cid
    result = post(client, '/v1/consultations', dict(consultation_id=cid)).json()
    for i in range(5):
        response = post(client, path + '/messages', message('Cough history ' + str(i), result['question_id']))
        assert response.status_code == 200, response.text
        result = response.json()
    generate_pending_snapshots(service)
    with service.store.read() as db:
        assert db.execute('SELECT COUNT(*) FROM internal_differential_snapshots').fetchone()[0] == 0
    assert not any(name == 'InternalDifferentialOutput' for name, _ in qwen.calls)
    qwen.decisions = [deepcopy(SUMMARY)]
    response = post(client, path + '/messages', message('No more concerns.', result['question_id']))
    assert response.json()['status'] == 'summary_generating'
    run_once(service)
    run_once(service)
    with service.store.read() as db:
        state = service.store.load(db, cid)
    assert state.get('internal_differential') is None
    assert len(state['internal_differential_history']) == 0
    assert not any(name == 'InternalDifferentialOutput' for name, _ in qwen.calls)
    assert not glm.calls


@pytest.mark.skip(reason='Hidden diagnosis generation temporarily disabled for delivery.')
def test_normal_http_conversation_automatically_generates_without_manual_worker_call(setup, monkeypatch):
    monkeypatch.setenv('INTERNAL_DIFFERENTIAL_MODE', 'every_5_turns')
    _, service, _, _ = setup
    router, glm, _ = router_for_tests()
    cid = new_id()
    router.select_profile(cid, 'qwen-flash')
    app = create_app(store=service.store, backend=service.backend, engine=router,
                     token='test-token', background=True, testing_ui=False)
    with TestClient(app) as client:
        client.headers['Authorization'] = 'Bearer test-token'
        result = post(client, '/v1/consultations', dict(consultation_id=cid)).json()
        for i in range(5):
            response = post(client, '/v1/consultations/' + cid + '/messages',
                            message('Cough history ' + str(i), result['question_id']))
            assert response.status_code == 200, response.text
            result = response.json()
        deadline = time.monotonic() + 10
        while True:
            with service.store.read() as db:
                row = db.execute('SELECT * FROM internal_differential_snapshots WHERE consultation_id=?', (cid,)).fetchone()
            if row and row['status'] in ('completed', 'failed'):
                break
            assert time.monotonic() < deadline, 'Automatic background generation did not finish.'
            time.sleep(.05)
        assert row['status'] == 'completed', row['error_type']
        assert row['patient_turn_count'] == 5
        assert json.loads(row['result_json'])['model'] == 'test-qwen'
        assert not glm.calls
