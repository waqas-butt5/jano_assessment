"""Exercise the model-profile router used by demo.run, not just core."""
import pytest

from core.app.interview_engine import PreIntakeReply
from core.app.engine import new_id
from demo.selectable_engine import SelectableInterviewEngine
from test_api import assert_idempotent_reply, setup, start, post, message
from test_initial_context_measurements import baseline_context, attach_context
from test_interview_engine import engine


@pytest.mark.parametrize('profile', ['glm-flashx', 'qwen-flash'])
def test_two_inability_replies_leave_measurement_setup_and_idempotent_retry_does_not_count_twice(setup, profile):
    client, service, _, _ = setup
    context = baseline_context()
    context['initial_measurements']['measurements'] = [r for r in context['initial_measurements']['measurements']
                                                       if r['metric'] != 'height_cm']
    context['initial_measurements'].update(outcome='not_completed', failure_reason='Height unavailable.')
    attach_context(service, context)
    service.engine, llm = routed_engine(profile)
    original = llm.generate_structured
    def generate(**kwargs):
        if kwargs['response_model'] is PreIntakeReply:
            return PreIntakeReply(intent='unavailable', confidence=1, reply='Can staff send or take the reading?')
        return original(**kwargs)
    llm.generate_structured = generate
    path, first = start(client)
    answer = message("I cannot take the measurement", first.get('question_id'))
    key = new_id()
    one = post(client, path + '/messages', answer, key)
    assert one.status_code == 200, one.text
    assert_idempotent_reply(one, post(client, path + '/messages', answer, key))
    with service.store.read() as db:
        saved = service.store.load(db, first['consultation_id'])
    assert saved['measurement_followup_attempts']['height_cm'] == 1
    two = post(client, path + '/messages', message("Staff cannot take it either", one.json().get('question_id')))
    assert two.status_code == 200, two.text
    assert two.json()['question'].endswith('Please tell me what health problem you have today.')
    with service.store.read() as db:
        saved = service.store.load(db, first['consultation_id'])
    assert saved['pre_intake']['phase'] == 'ready'
    assert saved['pending_measurement'] is None
    assert saved['interview_data']['patient_turn_count'] == 0
    assert saved['measurement_followup_attempts']['height_cm'] == 2
    assert saved['submissions'][-1]['outcome'] == 'not_completed'
    assert not saved['pre_intake']['declined_metrics']


def routed_engine(profile):
    router = object.__new__(SelectableInterviewEngine)
    first, first_llm = engine([])
    second, second_llm = engine([])
    router.engines = {'glm-flashx': first, 'qwen-flash': second}
    router.default_profile = profile
    router.consultation_profiles = {}
    return router, first_llm if profile == 'glm-flashx' else second_llm


@pytest.mark.parametrize('profile', ['glm-flashx', 'qwen-flash'])
def test_profile_routed_start_uses_introduction_and_recorded_readings(setup, profile):
    client, service, _, _ = setup
    attach_context(service, baseline_context())
    service.engine, llm = routed_engine(profile)
    _, response = start(client)
    assert response['question'].startswith("Hello, I'm here to help collect information")
    assert 'Your measurements have been recorded.' in response['question']
    assert response['question'].endswith('Please tell me what health problem you have today.')
    assert response['question'].count('Hello') == 1
    assert not llm.calls
    with service.store.read() as db:
        saved = service.store.load(db, response['consultation_id'])
    assert not any(t.get('turn_id') == 'A0' for t in saved['interview_data']['transcript'])


@pytest.mark.parametrize('profile', ['glm-flashx', 'qwen-flash'])
def test_profile_routed_repeat_explains_the_problem_before_requesting_readings(setup, profile):
    client, service, _, _ = setup
    context = baseline_context()
    for reading in context['initial_measurements']['measurements']:
        if reading['metric'] == 'bp_systolic':
            reading['value'] = 145
        if reading['metric'] == 'bp_diastolic':
            reading['value'] = 95
    attach_context(service, context)
    service.engine, _ = routed_engine(profile)
    _, response = start(client)
    assert response['action'] == 'request_measurement'
    assert response['reason'].startswith("Hello, I'm here to help collect information")
    assert 'readings need to be checked again' in response['reason']
    assert response['repeat_of_request_id'] == context['initial_measurements']['collection_id']


@pytest.mark.parametrize('profile', ['glm-flashx', 'qwen-flash'])
def test_profile_routed_missing_reading_refusal_is_recorded_immediately(setup, profile):
    client, service, _, _ = setup
    context = baseline_context()
    context['initial_measurements']['measurements'] = [r for r in context['initial_measurements']['measurements']
                                                      if r['metric'] != 'height_cm']
    context['initial_measurements'].update(outcome='not_completed', failure_reason='Height unavailable.')
    attach_context(service, context)
    service.engine, llm = routed_engine(profile)
    original = llm.generate_structured
    intents = iter(['refuse', 'confirm_refusal'])

    def generate(**kwargs):
        if kwargs['response_model'] is PreIntakeReply:
            return PreIntakeReply(intent=next(intents), confidence=1, reply='Understood.')
        return original(**kwargs)

    llm.generate_structured = generate
    path, first = start(client)
    assert first['action']=='request_measurement'
    assert first['reason'].startswith('Hello')
    second = post(client, path + '/messages', message('I prefer not to measure it.', first.get('question_id')))
    assert second.status_code == 200, second.text
    assert 'recorded that you declined height' in second.json()['question']
    assert 'Hello' not in second.json()['question']
    with service.store.read() as db:
        saved = service.store.load(db, path.split('/')[-1])
    assert saved['pre_intake']['introduction_sent'] is True
    assert saved['pre_intake']['phase'] == 'ready'
    assert saved['interview_data']['patient_turn_count'] == 0
