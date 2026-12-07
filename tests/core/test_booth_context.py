"""Booth setting and short patient replies stay contextual, without paid calls."""
import json

from core.app.interview_engine import BOOTH_CONTEXT, PreIntakeReply, PendingMeasurementReply, measurement_conversation_context
from core.app import pre_intake
from core.interview.llm import load_prompt
from test_api import setup, start, post, message
from test_interview_engine import engine
from test_initial_context_measurements import baseline_context, attach_context


def test_measurement_reply_context_preserves_actual_question_not_keyword_guess():
    state=dict(questions={'q':'Would you prefer to skip these measurements?'},
        current_question_id='q',audit=[dict(question='Would you prefer to skip these measurements?',answer='okay')])
    context=measurement_conversation_context(state,dict(text='okay',reply_to_question_id='q'))
    assert context['previous_question']=='Would you prefer to skip these measurements?'
    assert context['recent_exchanges'][-1]['answer']=='okay'
    assert BOOTH_CONTEXT['location']=='Jano booth'
    assert BOOTH_CONTEXT['onsite_staff_available'] is True
    assert 'blood_pressure_monitor' in BOOTH_CONTEXT['available_devices']


def test_not_measured_then_okay_has_booth_context_and_creates_measurement_task(setup):
    client,service,_,_=setup
    context=baseline_context()
    context['initial_measurements'].update(outcome='not_completed',failure_reason='Not measured yet.',measurements=[])
    attach_context(service,context)
    service.engine,llm=engine([])
    original=llm.generate_structured
    requests=[]
    question='Could the onsite staff help you take these measurements now?'
    def classify(**kwargs):
        if kwargs['response_model'] is PreIntakeReply:
            payload=json.loads(kwargs['user_prompt']);requests.append(payload)
            assert 'Jano booth' in kwargs['system_prompt']
            assert payload['consultation_setting']['onsite_staff_available'] is True
            if len(requests)==1:
                assert payload['patient_message']=='have not measured'
                return PreIntakeReply(intent='other',confidence=1,reply=question)
            assert payload['patient_message']=='okay'
            assert payload['conversation_context']['previous_question']==question
            assert payload['conversation_context']['recent_exchanges'][-1]['answer']=='okay'
            return PreIntakeReply(intent='measure',confidence=1,reply='Staff can help you here.')
        return original(**kwargs)
    llm.generate_structured=classify
    path,first=start(client)
    followup=post(client,path+'/messages',message('have not measured',first.get('question_id')))
    assert followup.status_code==200
    assert first['action']=='request_measurement'
    assert followup.json()['reason']==question
    assert followup.json()['mearsument_request_id']==first['mearsument_request_id']
    agreed=post(client,path+'/messages',message('okay',followup.json().get('question_id')))
    assert agreed.status_code==200,agreed.text
    assert agreed.json()['action']=='request_measurement'
    assert agreed.json()['status']=='waiting_measurement'
    assert agreed.json()['mearsument_request_id']==first['mearsument_request_id']
    assert set(agreed.json()['metrics'])==set(pre_intake.BASELINE_METRICS)
    with service.store.read() as db:
        stored=service.store.load(db,path.split('/')[-1])
    assert stored['pending_measurement'] is not None
    assert stored['pre_intake']['phase']=='waiting_readings'
    assert not any(item.get('followup_limit_reached') for item in stored['submissions'])
    assert not stored['measurement_followup_attempts']
    assert not stored['measurements']


def test_pending_measurement_classifier_receives_booth_and_previous_question():
    interview,llm=engine([])
    seen=[]
    def classify(**kwargs):
        seen.append(kwargs)
        return PendingMeasurementReply(intent='accept',confidence=1,reply='The onsite staff can help.')
    llm.generate_structured=classify
    task=dict(metrics=['temperature_c'],reason='Please ask the staff to repeat your temperature.',repeat_of_request_id='old')
    result=interview.pending_measurement_reply('okay',task,
        conversation_context=dict(previous_question=task['reason'],recent_exchanges=[]))
    assert result.intent=='accept'
    payload=json.loads(seen[0]['user_prompt'])
    assert payload['consultation_setting']==BOOTH_CONTEXT
    assert payload['conversation_context']['previous_question']==task['reason']
    assert 'Jano booth' in seen[0]['system_prompt']


def test_main_interview_prompt_has_same_booth_assumption_and_no_invented_results():
    prompt=load_prompt('baseline_decision_tracked.txt')
    assert 'The patient is at a Jano booth' in prompt
    assert 'onsite staff' in prompt
    assert 'Never invent current' in prompt
