"""One task accepts repeat and first-time readings with per-metric provenance."""
import pytest

from core.app import pre_intake
from test_api import setup, start, post, reading, message
from core.app.interview_engine import PreIntakeReply
from test_initial_context_measurements import baseline_context, attach_context
from test_interview_engine import engine
from test_pre_intake_review import ServiceDouble, state


@pytest.mark.parametrize('repeat_metrics', [
    ['bp_systolic', 'bp_diastolic'], ['temperature_c'],
])
def test_repeat_notice_also_lists_unmeasured_metrics(repeat_metrics):
    s = state(metrics=[m for m in pre_intake.BASELINE_METRICS if m not in ('spo2', 'weight_kg')])
    s['pending_measurement'] = dict(mearsument_request_id='repeat-task',
        repeat_of_request_id='initial-task', metrics=list(repeat_metrics), reason='Repeat needed.',
        repeat_measurement_ids={metric: 'old-' + metric for metric in repeat_metrics})
    s['interview_data'] = dict(transcript=[])
    response = pre_intake.advance(ServiceDouble(), s, dict(action='request_measurement'))
    pre_intake.introduce_once(s, response)
    assert response['reason'].startswith(pre_intake.INTRODUCTION)
    assert pre_intake.labels(repeat_metrics) in response['reason']
    assert "I also don't have readings for your oxygen level, weight" in response['reason']
    assert 'first' not in response['reason'] and 'next' not in response['reason']
    assert set(response['metrics']) == set(repeat_metrics) | {'spo2', 'weight_kg'}
    assert set(response['repeat_measurement_ids']) == set(repeat_metrics)
    assert response['repeat_of_request_id'] == 'initial-task'
    assert s['interview_data']['transcript'][-1]['text'] == response['reason']
    assert s['pre_intake']['missing_checked'] is True


def test_repeat_notice_does_not_reopen_declined_missing_readings():
    # 功能：已拒测的缺失指标不重新列为待补测。
    s = state(metrics=[m for m in pre_intake.BASELINE_METRICS if m not in ('spo2', 'weight_kg')])
    s['pre_intake']['declined_metrics'] = ['weight_kg']
    s['pending_measurement'] = dict(mearsument_request_id='repeat-task',
        repeat_of_request_id='initial-task', metrics=['temperature_c'],
        repeat_measurement_ids={'temperature_c': 'old-temperature'})
    response = pre_intake.advance(ServiceDouble(), s, dict(action='request_measurement'))
    assert 'oxygen level' in response['reason']
    assert 'weight' not in response['reason']


def test_repeat_only_notice_does_not_claim_other_readings_are_missing():
    # 功能：只有复测时保留简短提示，不虚构缺失值。
    s = state()
    s['pending_measurement'] = dict(mearsument_request_id='repeat-task',
        repeat_of_request_id='initial-task', metrics=['temperature_c'])
    response = pre_intake.advance(ServiceDouble(), s, dict(action='request_measurement'))
    assert response['reason'] == ('Your temperature reading needs to be checked again. '
                                  'Please ask the staff to help you repeat it.')


def test_already_handled_missing_readings_are_not_promised_again():
    # 功能：先前已处理但未取得的缺失值，不因另一次复测而重新开启补测。
    s = state(metrics=[m for m in pre_intake.BASELINE_METRICS if m != 'weight_kg'])
    s['pre_intake']['missing_checked'] = True
    s['pending_measurement'] = dict(mearsument_request_id='repeat-task',
        repeat_of_request_id='initial-task', metrics=['temperature_c'])
    response = pre_intake.advance(ServiceDouble(), s, dict(action='request_measurement'))
    assert 'weight' not in response['reason']
    assert 'missing readings next' not in response['reason']


def mixed_start(setup, missing=None):
    client, service, _, _ = setup
    context = baseline_context()
    missing = set(missing or {'spo2', 'heart_rate', 'height_cm', 'weight_kg'})
    initial = context['initial_measurements']
    initial['measurements'] = [r for r in initial['measurements'] if r['metric'] not in missing]
    for r in initial['measurements']:
        if r['metric'] == 'bp_systolic':
            r['value'] = 145
        elif r['metric'] == 'bp_diastolic':
            r['value'] = 95
    initial.update(outcome='not_completed', failure_reason='Other initial readings not yet measured.')
    attach_context(service, context)
    service.engine, llm = engine([])
    path, task = start(client)
    assert task['action'] == 'request_measurement'
    repeats = {'bp_systolic', 'bp_diastolic'} - missing
    assert set(task['metrics']) == repeats | missing
    assert 'to be checked again' in task['reason']
    old = {r['metric']: r['measurement_id'] for r in initial['measurements']}
    assert task['repeat_measurement_ids'] == {metric: old[metric] for metric in repeats}
    assert 'first' not in task['reason'] and 'next' not in task['reason']
    return client, service, llm, path, task


def submission(task, *, partial=False, bp=(120, 80)):
    values = [('bp_systolic', bp[0], 'mmHg'), ('bp_diastolic', bp[1], 'mmHg'),
              ('spo2', 98, '%'), ('heart_rate', 75, 'beats/min'),
              ('height_cm', 160, 'cm'), ('weight_kg', 60, 'kg')]
    rows = [reading(metric, value, unit, task['repeat_measurement_ids'].get(metric))
            for metric, value, unit in values if metric in task['metrics']
            and (not partial or metric.startswith('bp_'))]
    for row in rows:
        row['measured_at'] = rows[0]['measured_at']
        row['device_id'] = 'same-device'  # Mixed phases can come from the same physical device.
    return dict(mearsument_request_id=task['mearsument_request_id'],
                outcome='not_completed' if partial else 'completed',
                failure_reason='Other readings unavailable.' if partial else None, measurements=rows)


def snapshot(service, task):
    with service.store.read() as db:
        return service.store.load(db, task['consultation_id'])


def test_http_one_task_accepts_repeat_and_first_readings(setup):
    client, service, llm, path, task = mixed_start(setup)
    assert "I also don't have readings for your oxygen level, pulse, height, weight" in task['reason']
    body = submission(task)
    response = post(client, path + '/measurements', body)
    assert response.status_code == 200, response.text
    assert response.json()['action'] == 'ask_question'
    assert 'Hello' not in response.json()['question']
    saved = snapshot(service, task)
    assert saved['pending_measurement'] is None
    assert len(saved['measurements']) == 9
    assert saved['submissions'][-1] == body
    assert saved['interview_data']['patient_turn_count'] == 0
    assert not llm.calls


@pytest.mark.parametrize('invalid', ['missing_repeat_id', 'first_has_repeat_id', 'outside_task'])
def test_mixed_provenance_is_validated_before_mutation(setup, invalid):
    client, service, _, path, task = mixed_start(setup)
    body = submission(task)
    if invalid == 'missing_repeat_id':
        body['measurements'][0]['repeat_of_measurement_id'] = None
    elif invalid == 'first_has_repeat_id':
        # A reference to any old reading is not valid for a first measurement.
        body['measurements'][-1]['repeat_of_measurement_id'] = body['measurements'][0]['repeat_of_measurement_id']
    else:
        body.update(outcome='not_completed', failure_reason='Partial')
        body['measurements'].append(reading('temperature_c', 36.7, '°C'))
    before = snapshot(service, task)
    response = post(client, path + '/measurements', body)
    assert response.status_code == 409, response.text
    after = snapshot(service, task)
    assert after['measurements'] == before['measurements']
    assert after['pending_measurement'] == before['pending_measurement']


def test_repeat_cannot_reference_an_unassigned_reading_of_the_same_metric(setup):
    client, service, _, path, task = mixed_start(setup)
    unrelated = reading('bp_systolic', 130, 'mmHg')
    with service.store.transaction() as db:
        saved = service.store.load(db, task['consultation_id'])
        saved['measurements'].append(dict(unrelated, quality='valid'))
        service.store.save(db, saved)
    body = submission(task)
    body['measurements'][0]['repeat_of_measurement_id'] = unrelated['measurement_id']
    response = post(client, path + '/measurements', body)
    assert response.status_code == 409, response.text
    assert snapshot(service, task)['pending_measurement'] == task_without_response_fields(task)


def task_without_response_fields(task):
    return {key: value for key, value in task.items()
            if key in ('mearsument_request_id', 'metrics', 'reason', 'repeat_of_request_id', 'repeat_measurement_ids')}


def test_empty_partial_mixed_submission_does_not_fabricate_or_mark_refused(setup):
    client, service, _, path, task = mixed_start(setup)
    response = post(client, path + '/measurements', dict(
        mearsument_request_id=task['mearsument_request_id'], outcome='not_completed',
        failure_reason='Staff could not obtain the requested readings.', measurements=[]))
    assert response.status_code == 200, response.text
    assert response.json()['action'] == 'ask_question'
    saved = snapshot(service, task)
    assert len(saved['measurements']) == 3
    assert not saved['pre_intake']['declined_metrics']
    assert saved['submissions'][-1]['outcome'] == 'not_completed'
    assert saved['pending_measurement'] is None


@pytest.mark.parametrize('bp,expected', [((120, 80), 'interviewing'), ((185, 125), 'escalated')])
def test_partial_submission_checks_actual_repeats_without_filling_blanks(setup, bp, expected):
    client, service, _, path, task = mixed_start(setup)
    response = post(client, path + '/measurements', submission(task, partial=True, bp=bp))
    assert response.status_code == 200, response.text
    assert response.json()['status'] == expected
    saved = snapshot(service, task)
    assert len(saved['measurements']) == 5
    assert saved['submissions'][-1]['outcome'] == 'not_completed'
    assert saved['pre_intake']['declined_metrics'] == []
    assert saved['pending_measurement'] is None
    assert saved['interview_data']['patient_turn_count'] == 0


def test_same_device_can_mix_repeat_systolic_and_first_diastolic(setup):
    client, service, _, path, task = mixed_start(setup, missing={'bp_diastolic', 'height_cm'})
    body = submission(task, bp=(120, 95))
    response = post(client, path + '/measurements', body)
    assert response.status_code == 200, response.text
    # The first diastolic reading still needs confirmation; it is not a confirmed repeat.
    next_task = response.json()
    assert next_task['action'] == 'request_measurement'
    assert next_task['repeat_measurement_ids'] == {'bp_diastolic': body['measurements'][1]['measurement_id']}
    assert next_task['metrics'] == ['bp_diastolic']


@pytest.mark.parametrize('refuse', [False, True])
def test_mixed_task_keeps_chat_and_explicit_refusal_available(setup, refuse):
    client, service, llm, path, task = mixed_start(setup)
    original = llm.generate_structured
    def generate(**kwargs):
        if kwargs['response_model'] is PreIntakeReply:
            return PreIntakeReply(intent='refuse' if refuse else 'measure', confidence=1,
                                 reply='Staff can help here.')
        return original(**kwargs)
    llm.generate_structured = generate
    text = 'I do not want any of these measurements.' if refuse else 'okay'
    response = post(client, path + '/messages', message(text))
    assert response.status_code == 200, response.text
    saved = snapshot(service, task)
    assert len(saved['measurements']) == 3
    assert saved['interview_data']['patient_turn_count'] == 0
    if refuse:
        assert response.json()['action'] == 'ask_question'
        assert saved['pending_measurement'] is None
        assert set(saved['submissions'][-1]['declined_metrics']) == set(task['metrics'])
    else:
        assert response.json()['mearsument_request_id'] == task['mearsument_request_id']
        assert response.json()['repeat_measurement_ids'] == task['repeat_measurement_ids']
        assert saved['pending_measurement']['metrics'] == task['metrics']
