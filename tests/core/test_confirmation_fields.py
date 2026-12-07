"""Optional patient wording and acknowledgement in summary confirmation."""
import pytest

from core.app.contract import validate
from core.app.worker import run_once
from core.app.patient_messages import SUMMARY_REVISING
from test_api import setup, start, post, message, generate_summary, confirmation


# 功能：确认与修改都保留患者原话，响应提示不改变原有状态转换。
@pytest.mark.parametrize('decision', ['confirm', 'request_changes'])
def test_confirmation_preserves_patient_text_and_returns_message(setup, decision):
    client, service, _, _ = setup
    path, first = start(client)
    answer = post(client, path + '/messages', message('Cough for three days.', first['question_id'])).json()
    preview = generate_summary(client, service, path, answer['question_id'])
    body = confirmation(preview, decision)
    body['text'] = "Yes, that's correct." if decision == 'confirm' else 'It has lasted five days, not three.'
    response = post(client, path + '/summary-confirmations', body)
    assert response.status_code == 202
    result = response.json()
    validate('SummaryReplyResponse', result)
    assert result['status'] == ('completed' if decision == 'confirm' else 'summary_revising')
    assert result['message'] == ('Thank you. Please wait for the clinician to join.' if decision == 'confirm'
                                 else SUMMARY_REVISING)
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    saved = state['confirmation'] if decision == 'confirm' else state['corrections'][-1]
    assert saved['patient_text'] == body['text']
    assert saved['corrections_context'] == (body['text'] if decision == 'request_changes' else '')
