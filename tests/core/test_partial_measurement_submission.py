"""Blank manual readings use the existing incomplete-acquisition contract."""
import pytest

from core.app.interview_engine import PreIntakeReply
from test_api import setup, start, post, message, reading
from test_initial_context_measurements import baseline_context, attach_context
from test_interview_engine import engine


@pytest.mark.parametrize('values', [
    [],
    [('temperature_c', 36.7, '°C')],
    [('temperature_c', 36.7, '°C'), ('spo2', 98, '%'), ('heart_rate', 75, 'beats/min')],
])
def test_partial_baseline_submission_keeps_values_and_continues_without_filling_blanks(setup, values):
    client, service, _, _ = setup
    context = baseline_context()
    context['initial_measurements'].update(
        outcome='not_completed', failure_reason='Not measured yet.', measurements=[])
    attach_context(service, context)
    service.engine, llm = engine([])
    original = llm.generate_structured
    def generate(**kwargs):
        if kwargs['response_model'] is PreIntakeReply:
            return PreIntakeReply(intent='measure', confidence=1, reply='Staff can help.')
        return original(**kwargs)
    llm.generate_structured = generate
    path, first = start(client)
    task = post(client, path + '/messages', message('Yes, please measure.', first.get('question_id'))).json()
    assert task['action'] == 'request_measurement'
    measurements = [reading(*value) for value in values]
    body = dict(mearsument_request_id=task['mearsument_request_id'], outcome='completed',
                failure_reason=None, measurements=measurements)
    # Partial data must not be mislabeled as a fully completed task.
    assert post(client, path + '/measurements', body).status_code in (409, 422)
    body.update(outcome='not_completed', failure_reason='No readings provided for remaining metrics.')
    response = post(client, path + '/measurements', body)
    assert response.status_code == 200, response.text
    assert response.json()['action'] == 'ask_question'
    with service.store.read() as db:
        saved = service.store.load(db, path.split('/')[-1])
    assert saved['pre_intake']['phase'] == 'ready'
    assert saved['pending_measurement'] is None
    assert not saved['pre_intake']['declined_metrics']
    assert saved['submissions'][-1]['outcome'] == 'not_completed'
    assert {r['metric']: r['value'] for r in saved['measurements']} == {
        metric: value for metric, value, _ in values}
    assert not any(r['value'] == 0 for r in saved['measurements'])
    assert {r['measurement_id'] for r in saved['measurements']} == {
        r['measurement_id'] for r in measurements}
