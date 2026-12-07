"""Patient-visible text and natural-language review use the production API."""
from types import SimpleNamespace

import pytest

from core.app.patient_messages import SUMMARY_CHECK_REQUEST, SUMMARY_GENERATING, SUMMARY_REVISING, CLINICIAN_HANDOFF
from core.app.worker import run_once
from core.app.engine import new_id
from core.app.contract import validate
from test_api import assert_idempotent_reply, setup, start, post, message, generate_summary, confirmation


@pytest.mark.parametrize('decision,status,action,text', [
    ('confirm', 'completed', 'close_conversation', "Yes, that's right."),
    ('request_changes', 'summary_revising', 'generate_summary', 'Mostly right, but the cough started Monday.'),
    ('clarify', 'summary_pending_confirmation', 'clarify_summary', "I'm not sure what you mean."),
])
def test_spoken_reply_is_interpreted_and_persisted(setup, decision, status, action, text):
    client, service, received, _ = setup
    path, first = start(client)
    preview = generate_summary(client, service, path, first['question_id'])
    assert preview['patient_confirmation_text'].endswith(SUMMARY_CHECK_REQUEST)
    assert preview['patient_confirmation_text'].endswith('\n\n' + SUMMARY_CHECK_REQUEST)
    seen = []
    def interpret(state, reply):
        seen.append(reply)
        return SimpleNamespace(decision=decision)
    service.engine.interpret_summary_reply = interpret
    body = dict(message_id=new_id(), summary_id=preview['summary_id'],
                summary_version=preview['summary_version'], text=text, occurred_at=preview['generated_at'])
    key = new_id()
    response = post(client, path + '/summary-confirmations', body, key)
    assert response.status_code == 202, response.text
    result = response.json()
    assert (result['decision'], result['status'], result['action']) == (decision, status, action)
    assert_idempotent_reply(response, post(client, path + '/summary-confirmations', body, key))
    assert seen == [text]
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    assert state['summary_replies'][-1]['text'] == text
    if decision == 'confirm':
        assert result['message'] == CLINICIAN_HANDOFF
        assert 'physician_summary' not in result
        assert 'Subjective' in client.get(path + '/physician_summary').json()['physician_summary_text']
        assert state['physician_summary_package']['summary_version'] == preview['summary_version']
        assert state['confirmation']['patient_text'] == text
        run_once(service)
        assert [path.rsplit('/', 1)[-1] for path, _, _ in received] == ['summary-previews', 'physician_summary']
        validate('PatientSummaryPreview', received[0][1])
        notice = received[1][1]
        validate('PhysicianSummaryNotice', notice)
        assert notice['confirmation_status'] == 'confirmed'
        assert notice['confirmed_at'] == body['occurred_at']

    elif decision == 'request_changes':
        assert 'physician_summary' not in result
        assert state['physician_summary_package']['summary_version'] == preview['summary_version']
        assert client.get(path + '/physician_summary').status_code == 409
        assert result['message'] == SUMMARY_REVISING
        assert state['corrections'][-1]['corrections_context'] == text
        run_once(service)
        with service.store.read() as db:
            revised = service.store.load(db, path.split('/')[-1])
        assert revised['latest_summary_version'] == 2
    else:
        assert 'physician_summary' not in result
        assert state['physician_summary_package']['summary_version'] == preview['summary_version']
        assert client.get(path + '/physician_summary').status_code == 409
        assert state.get('confirmation') is None
        assert state['corrections'] == []


def test_interpretation_failure_does_not_confirm(setup):
    client, service, _, _ = setup
    path, first = start(client)
    preview = generate_summary(client, service, path, first['question_id'])
    def fail(*args):
        raise RuntimeError('Unavailable')
    service.engine.interpret_summary_reply = fail
    from core.app.engine import new_id
    response = post(client, path + '/summary-confirmations', dict(message_id=new_id(), summary_id=preview['summary_id'],
        summary_version=1, text='Yes', occurred_at=preview['generated_at']))
    assert response.status_code == 503
    assert client.get(path + '/status').json()['status'] == 'summary_pending_confirmation'


def test_structured_review_response_contains_real_message(setup):
    client, service, _, _ = setup
    path, first = start(client)
    result = post(client, path + '/messages', message('/summary', first['question_id'])).json()
    assert result['message'] == SUMMARY_GENERATING
    run_once(service)
    with service.store.read() as db:
        preview = service.store.load(db, path.split('/')[-1])['summary_history'][-1]
    response = post(client, path + '/summary-confirmations', confirmation(preview)).json()
    assert response['message'] == CLINICIAN_HANDOFF
