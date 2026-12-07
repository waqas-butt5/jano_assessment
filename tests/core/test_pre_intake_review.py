from types import SimpleNamespace

import pytest

from core.app import pre_intake
from test_api import setup, start, post, message
from test_initial_context_measurements import baseline_context, attach_context
from test_interview_engine import engine, ASK, MEASURE
from core.app.interview_engine import PreIntakeReply


def test_unclear_measurement_replies_do_not_count_as_barriers_or_skip_measurements():
    s = state(metrics=[])
    service = ServiceDouble('other')
    pre_intake.advance(service, s, {})
    first = pre_intake.handle_message(service, s, {'message_id': 'one', 'text': "I don't know"}, [])
    assert s['pre_intake']['phase'] == 'waiting_readings'
    assert first['action'] == 'request_measurement'
    second = pre_intake.handle_message(service, s, {'message_id': 'two', 'text': "I'm not sure"}, [])
    assert second['action'] == 'request_measurement'
    assert s['pre_intake']['phase'] == 'waiting_readings'
    assert not s['submissions']
    assert s['pre_intake']['declined_metrics'] == []
    assert s['measurements'] == []
    assert not s['measurement_followup_attempts']


def test_unresolved_repeat_keeps_original_readings_and_review_note():
    from copy import deepcopy
    s = state()
    original = deepcopy(s['measurements'])
    s['pre_intake']['phase'] = 'waiting_readings'
    s['pending_measurement'] = dict(mearsument_request_id='repeat-task', repeat_of_request_id='initial-task',
                                   metrics=['heart_rate'], reason='Please repeat your pulse.')
    s['interview_data'] = dict(review_required=False)
    service = ServiceDouble('unavailable')
    first = pre_intake.handle_message(service, s, {'message_id': 'one', 'text': "I cannot take the measurement"}, [])
    assert 'onsite staff' in first['reason']
    response = pre_intake.handle_message(service, s, {'message_id': 'two', 'text': "Staff cannot take it either"}, [])
    assert s['pending_measurement'] is None
    assert s['pre_intake']['phase'] == 'ready'
    assert s['measurements'] == original
    assert s['submissions'][-1]['repeat_of_request_id'] == 'initial-task'
    assert s['interview_data']['review_required'] is True
    assert 'requested repeat was not obtained' in s['measurement_followup_notes'][-1]
    assert 'Please tell me what health problem' in response['question']


def test_pending_mid_interview_measurement_unknown_twice_remains_pending(setup):
    client, service, _, _ = setup
    service.engine, _ = engine([MEASURE, ASK])
    path, first = start(client)
    task = post(client, path + '/messages', message('I have a cough.', first.get('question_id'))).json()
    assert task['action'] == 'request_measurement'
    one = post(client, path + '/messages', message("I don't know"))
    assert one.status_code == 200, one.text
    assert one.json()['action'] == 'request_measurement'
    two = post(client, path + '/messages', message("I'm not sure"))
    assert two.status_code == 200, two.text
    assert two.json()['action'] == 'request_measurement'
    with service.store.read() as db:
        saved = service.store.load(db, first['consultation_id'])
    assert saved['pending_measurement'] is not None
    assert not saved['measurement_followup_attempts']
    assert not any(s.get('followup_limit_reached') for s in saved['submissions'])


def test_second_pre_intake_reply_with_emergency_is_not_skipped_by_measurement_limit(setup):
    client, service, _, _ = setup
    context = baseline_context()
    context['initial_measurements']['measurements'] = [r for r in context['initial_measurements']['measurements']
                                                       if r['metric'] != 'height_cm']
    context['initial_measurements'].update(outcome='not_completed', failure_reason='Height unavailable.')
    attach_context(service, context)
    service.engine, llm = engine([])
    original = llm.generate_structured
    def generate(**kwargs):
        if kwargs['response_model'] is PreIntakeReply:
            return PreIntakeReply(intent='other', confidence=0, reply='Can staff send the reading?')
        return original(**kwargs)
    llm.generate_structured = generate
    path, first = start(client)
    one = post(client, path + '/messages', message("I don't know", first.get('question_id')))
    two = post(client, path + '/messages', message('I have severe chest pain.', one.json().get('question_id')))
    assert two.status_code == 200, two.text
    assert two.json()['status'] == 'escalated'
    with service.store.read() as db:
        saved = service.store.load(db, first['consultation_id'])
    assert saved['measurement_followup_attempts'].get('height_cm', 0) == 0
    assert not any(s.get('followup_limit_reached') for s in saved['submissions'])


@pytest.mark.parametrize('intent', ['measure', 'accept', 'other', 'unclear', 'ask_reason', None])
def test_non_barrier_intents_do_not_consume_measurement_limit(intent):
    s = {}
    for i in range(3):
        assert not pre_intake.measurement_reply_limit_reached(
            s, ['height_cm'], {'message_id': str(i)}, intent=intent)
    assert not s['measurement_followup_attempts']
    assert not s['measurement_followup_sources']


def test_barrier_counter_is_per_metric_and_message_idempotent():
    s = {}
    assert not pre_intake.measurement_reply_limit_reached(
        s, ['height_cm'], {'message_id': 'one'}, intent='unavailable')
    assert not pre_intake.measurement_reply_limit_reached(
        s, ['height_cm'], {'message_id': 'one'}, intent='unavailable')
    assert not pre_intake.measurement_reply_limit_reached(
        s, ['weight_kg'], {'message_id': 'two'}, intent='refuse')
    assert s['measurement_followup_attempts'] == {'height_cm': 1, 'weight_kg': 1}
    assert pre_intake.measurement_reply_limit_reached(
        s, ['height_cm'], {'message_id': 'three'}, intent='unavailable')


def test_legacy_unclear_reply_count_does_not_spend_new_barrier_budget():
    s = {'measurement_followup_attempts': {'height_cm': 2},
         'measurement_followup_sources': {'height_cm': ['old-one', 'old-two']}}
    assert not pre_intake.measurement_reply_limit_reached(
        s, ['height_cm'], {'message_id': 'new-one'}, intent='unavailable')
    assert s['measurement_followup_attempts']['height_cm'] == 1
    assert s['legacy_measurement_followup']['attempts']['height_cm'] == 2


def test_unavailability_then_agreement_creates_task_without_unavailable_record():
    s = state(metrics=[])
    pre_intake.advance(ServiceDouble(), s, {})
    pre_intake.handle_message(ServiceDouble('unavailable'), s,
                             {'message_id': 'one', 'text': 'I cannot measure it'}, [])
    result = pre_intake.handle_message(ServiceDouble('measure'), s,
                                      {'message_id': 'two', 'text': 'Okay, staff can help'}, [])
    assert result['action'] == 'request_measurement'
    assert s['pending_measurement']
    assert not s['submissions']
    assert set(s['measurement_followup_attempts'].values()) == {1}


def test_agreement_is_not_overridden_even_after_existing_barrier_count_reaches_limit():
    s = state(metrics=[])
    pre_intake.advance(ServiceDouble(), s, {})
    for mid in ('one', 'two'):
        pre_intake.measurement_reply_limit_reached(
            s, list(pre_intake.BASELINE_METRICS), {'message_id': mid}, intent='unavailable')
    result = pre_intake.handle_message(ServiceDouble('measure'), s,
                                      {'message_id': 'three', 'text': 'Okay, please measure'}, [])
    assert result['action'] == 'request_measurement'
    assert s['pending_measurement']
    assert not s['submissions']


def test_repeated_explicit_refusal_is_declined_not_unavailable():
    s = state(metrics=[])
    pre_intake.advance(ServiceDouble(), s, {})
    pre_intake.handle_message(ServiceDouble('refuse'), s, {'message_id': 'one', 'text': 'No thanks'}, [])
    pre_intake.handle_message(ServiceDouble('refuse'), s, {'message_id': 'two', 'text': 'I still refuse'}, [])
    assert s['submissions'][-1]['outcome'] == 'declined'
    assert 'unavailable_metrics' not in s['submissions'][-1]
    assert s['pre_intake']['phase'] == 'ready'


def test_pending_measurement_explicit_inability_twice_returns_to_interview(setup):
    from core.app.interview_engine import PendingMeasurementReply
    client, service, _, _ = setup
    service.engine, llm = engine([MEASURE, ASK])
    original = llm.generate_structured
    def generate(**kwargs):
        if kwargs['response_model'] is PendingMeasurementReply:
            return PendingMeasurementReply(intent='unavailable', confidence=1,
                                           reply='Could the onsite staff help?')
        return original(**kwargs)
    llm.generate_structured = generate
    path, first = start(client)
    task = post(client, path + '/messages', message('I have a cough.', first.get('question_id'))).json()
    one = post(client, path + '/messages', message('I cannot take that measurement'))
    assert one.json()['mearsument_request_id'] == task['mearsument_request_id']
    two = post(client, path + '/messages', message('Staff cannot take it either'))
    assert two.status_code == 200, two.text
    assert two.json()['action'] == 'ask_question'
    with service.store.read() as db:
        saved = service.store.load(db, first['consultation_id'])
    assert saved['pending_measurement'] is None
    assert saved['submissions'][-1]['followup_limit_reached']
    assert saved['submissions'][-1]['measurements'] == []


class ServiceDouble:
    def __init__(self, intent='other'):
        self.engine = SimpleNamespace(first_question=lambda context: 'Thank you. Please tell me what health problem you have today.',
            on_pre_intake_message=lambda state, body: dict(action='pre_intake_reply', intent=intent,
                                                         confidence=1, reply='Recorded.'))

    def ask(self, state, question):
        state['status'] = 'interviewing'
        return dict(action='ask_question', question=question, status='interviewing')

    def apply_decision(self, state, decision, sources, notifications):
        if decision['action'] == 'explain_measurement':
            task = state['pending_measurement']
            task['reason'] = decision['reason']
            return dict(action='request_measurement',status='waiting_measurement',**task)
        if decision['action'] == 'request_measurement':
            task = dict(mearsument_request_id='task', metrics=decision['metrics'],
                        reason=decision['reason'], repeat_of_request_id=None)
            state['pending_measurement'] = task
            return dict(action='request_measurement', status='waiting_measurement', **task)
        return decision


def state(metrics=pre_intake.BASELINE_METRICS):
    return dict(context={}, measurements=[dict(metric=m, value=10, quality='valid') for m in metrics],
                submissions=[], pending_measurement=None,
                pre_intake=dict(phase='checking', missing_checked=False, declined_metrics=[]))


def test_complete_readings_get_neutral_acknowledgement_and_opening():
    result = pre_intake.advance(ServiceDouble(), state(), {})
    assert result['question'].startswith('Your measurements have been recorded.')
    assert 'normal' not in result['question']
    assert result['question'].endswith('Please tell me what health problem you have today.')
    assert 'Hello' not in result['question']


def test_declined_metric_is_not_reopened_when_initial_review_advances():
    s = state(metrics=[m for m in pre_intake.BASELINE_METRICS if m != 'height_cm'])
    s['pre_intake']['declined_metrics'] = ['height_cm']
    result = pre_intake.advance(ServiceDouble(), s, {})
    assert result['action'] == 'ask_question'
    assert s['pending_measurement'] is None
    assert s['pre_intake']['phase'] == 'ready'


def test_missing_readings_are_asked_once_not_filled_in():
    s = state(metrics=[])
    first = pre_intake.advance(ServiceDouble(), s, {})
    assert first['action'] == 'request_measurement'
    assert "I don't have readings for your" in first['reason']
    assert s['measurements'] == []
    assert s['pre_intake']['phase'] == 'waiting_readings'


def test_explicit_refusal_records_exact_metrics_and_continues_without_another_gate():
    s = state(metrics=[])
    pre_intake.advance(ServiceDouble(), s, {})
    first = pre_intake.handle_message(ServiceDouble('refuse'), s, {'message_id': 'one', 'text': 'No thanks'}, [])
    assert s['submissions'][-1]['outcome'] == 'declined'
    assert s['submissions'][-1]['declined_metrics'] == list(pre_intake.BASELINE_METRICS)
    assert s['pre_intake']['phase'] == 'ready'
    assert 'recorded that you declined' in first['question']


def test_patient_can_change_mind_during_refusal_confirmation():
    s = state(metrics=[])
    pre_intake.advance(ServiceDouble(), s, {})
    s['pre_intake'].update(phase='confirm_refusal',refusal_metrics=list(pre_intake.BASELINE_METRICS))
    result = pre_intake.handle_message(ServiceDouble('measure'), s, {'message_id': 'two', 'text': 'Actually measure them'}, [])
    assert result['action'] == 'request_measurement'
    assert not s['submissions']


@pytest.mark.parametrize('status', ['escalated', 'paused'])
def test_safety_actions_take_precedence(status):
    s = state(metrics=[])
    response = dict(action='enter_alert' if status == 'escalated' else 'close_conversation', status=status)
    assert pre_intake.advance(ServiceDouble(), s, response) == response




def test_http_missing_measurement_refusal_is_recorded_without_consuming_interview_turns(setup):
    client, service, _, _ = setup
    context = baseline_context()
    context['initial_measurements']['measurements'] = [r for r in context['initial_measurements']['measurements']
                                                      if r['metric'] != 'height_cm']
    context['initial_measurements'].update(outcome='not_completed', failure_reason='Height missing.')
    attach_context(service, context)
    service.engine, llm = engine([])
    original = llm.generate_structured
    intents = iter(['refuse', 'confirm_refusal'])

    def generate(**kwargs):
        if kwargs['response_model'] is PreIntakeReply:
            return PreIntakeReply(intent=next(intents), confidence=1, reply='Understood.')
        return original(**kwargs)

    llm.generate_structured = generate
    path, first = start(client)
    assert first['action'] == 'request_measurement'
    second = post(client, path + '/messages', message('I prefer not to measure my height.')).json()
    assert second['question'].endswith('Please tell me what health problem you have today.')
    with service.store.read() as db:
        saved = service.store.load(db, path.split('/')[-1])
    assert saved['interview_data']['patient_turn_count'] == 0
    assert saved['submissions'][-1]['declined_metrics'] == ['height_cm']
    assert saved['pre_intake']['phase'] == 'ready'


def test_introduction_is_sent_once_and_saved_as_the_actual_question():
    s = state()
    s['questions'] = {'q1': 'Your measurements have been recorded. What health problem do you have?'}
    response = dict(action='ask_question', question_id='q1', question=s['questions']['q1'])
    pre_intake.introduce_once(s, response)
    assert response['question'].startswith("Hello, I'm here to help collect information")
    assert s['questions']['q1'] == response['question']
    pre_intake.introduce_once(s, response)
    assert response['question'].count("Hello, I'm") == 1


def test_repeat_request_gets_introduction_without_claiming_values_are_normal():
    s = state()
    s['pending_measurement'] = dict(mearsument_request_id='task', reason='Your temperature reading needs to be checked again.')
    response = dict(action='request_measurement', reason=s['pending_measurement']['reason'])
    pre_intake.introduce_once(s, response)
    assert response['reason'].startswith(pre_intake.INTRODUCTION)
    assert 'checked again' in response['reason']
    assert s['pending_measurement']['reason'] == response['reason']
    assert 'normal' not in response['reason']


def test_backend_repeat_decline_is_recorded_without_another_confirmation(setup):
    client, service, _, _ = setup
    context = baseline_context()
    for r in context['initial_measurements']['measurements']:
        if r['metric'] == 'bp_systolic':
            r['value'] = 145
        if r['metric'] == 'bp_diastolic':
            r['value'] = 95
    attach_context(service, context)
    service.engine, llm = engine([])
    original = llm.generate_structured

    def generate(**kwargs):
        if kwargs['response_model'] is PreIntakeReply:
            return PreIntakeReply(intent='confirm_refusal', confidence=1, reply='Understood.')
        return original(**kwargs)

    llm.generate_structured = generate
    path, task = start(client)
    assert task['action'] == 'request_measurement'
    refusal = post(client, path + '/measurements', dict(
        mearsument_request_id=task['mearsument_request_id'], outcome='declined',
        failure_reason='Patient does not wish to repeat.', measurements=[]))
    assert refusal.status_code == 200, refusal.text
    assert refusal.json()['question'].endswith('Please tell me what health problem you have today.')
    with service.store.read() as db:
        saved = service.store.load(db, path.split('/')[-1])
    assert saved['submissions'][-1]['declined_metrics'] == task['metrics']
    assert saved['interview_data']['patient_turn_count'] == 0


def test_volunteered_complaint_is_used_without_repeating_opening(setup):
    client, service, _, _ = setup
    context = baseline_context()
    context['initial_measurements']['measurements'] = [r for r in context['initial_measurements']['measurements']
                                                      if r['metric'] != 'height_cm']
    context['initial_measurements'].update(outcome='not_completed', failure_reason='Height missing.')
    attach_context(service, context)
    service.engine, llm = engine([ASK])
    original = llm.generate_structured

    def generate(**kwargs):
        if kwargs['response_model'] is PreIntakeReply:
            return PreIntakeReply(intent='unavailable', confidence=1, reply='Recorded.',
                                  chief_concern='cough for two days')
        return original(**kwargs)

    llm.generate_structured = generate
    path, first = start(client)
    reply = post(client, path + '/messages', message(
        'My height is not available. I have a cough for two days.', first.get('question_id')))
    assert reply.status_code == 200, reply.text
    assert 'onsite staff' in reply.json()['reason']
    reply = post(client, path + '/messages', message(
        'Staff cannot measure my height either.', reply.json().get('question_id')))
    assert reply.status_code == 200, reply.text
    assert 'Please tell me what health problem' not in reply.json()['question']
    with service.store.read() as db:
        saved = service.store.load(db, path.split('/')[-1])
    assert saved['pre_intake']['chief_concern'] == 'cough for two days'
    assert saved['interview_data']['coverage_state']['chief_concern']['status'] == 'known'
    assert 'B1' in saved['interview_data']['coverage_state']['chief_concern']['source_turn_ids']
