"""Measurement entry is available without a chat-consent gate; requests remain serialized."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from core.app.contract import validate
from core.app.engine import new_id
from core.app.interview_engine import PreIntakeReply
from test_api import setup, start, post, message, reading, assert_idempotent_reply
from test_initial_context_measurements import baseline_context, attach_context
from test_interview_engine import engine


VALUES=[('bp_systolic',120,'mmHg'),('bp_diastolic',80,'mmHg'),('spo2',98,'%'),
        ('heart_rate',75,'beats/min'),('temperature_c',36.7,'°C'),
        ('height_cm',160,'cm'),('weight_kg',60,'kg')]


def missing_start(setup, reply=None, missing=None):
    client,service,_,_=setup
    context=baseline_context()
    missing=set(missing or [metric for metric,_,_ in VALUES])
    context['initial_measurements'].update(outcome='not_completed',failure_reason='Initial readings missing.')
    context['initial_measurements']['measurements']=[
        r for r in context['initial_measurements']['measurements'] if r['metric'] not in missing]
    attach_context(service,context)
    service.engine,llm=engine([])
    original=llm.generate_structured
    if reply is not None:
        def generate(**kwargs):
            return reply(kwargs) if kwargs['response_model'] is PreIntakeReply else original(**kwargs)
        llm.generate_structured=generate
    path,task=start(client)
    assert task['action']=='request_measurement'
    assert set(task['metrics'])==missing
    assert task['status']=='waiting_measurement'
    assert task['reason'].startswith("Hello, I'm here")
    validate('StartResponse',task)
    return client,service,llm,path,task


def results(task):
    readings=[reading(metric,value,unit) for metric,value,unit in VALUES if metric in task['metrics']]
    for item in readings:
        item['measured_at']=readings[0]['measured_at']
    return dict(mearsument_request_id=task['mearsument_request_id'],outcome='completed',
                failure_reason=None,measurements=readings)


def saved_state(service,task):
    with service.store.read() as db:
        return service.store.load(db,task['consultation_id'])


def test_readings_can_be_submitted_immediately_without_any_patient_agreement(setup):
    client,service,llm,path,task=missing_start(setup)
    assert not llm.calls
    assert saved_state(service,task)['interview_data']['patient_turn_count']==0
    response=post(client,path+'/measurements',results(task))
    assert response.status_code==200,response.text
    assert response.json()['action']=='ask_question'
    saved=saved_state(service,task)
    assert saved['pending_measurement'] is None
    assert saved['pre_intake']['phase']=='ready'
    assert len(saved['measurements'])==7
    assert saved['interview_data']['patient_turn_count']==0
    assert not llm.calls


def test_classifier_failure_or_unclear_chat_cannot_hide_or_close_the_form(setup):
    def fail(kwargs):
        raise RuntimeError('Synthetic classifier failure')
    client,service,_,path,task=missing_start(setup,fail)
    key=new_id()
    body=message('oh i forgot that')
    first=post(client,path+'/messages',body,key)
    assert first.status_code==200,first.text
    assert_idempotent_reply(first, post(client,path+'/messages',body,key))
    for text in ('okay',"I don't know", 'I have finished; staff will send the values'):
        response=post(client,path+'/messages',message(text))
        assert response.status_code==200,response.text
        assert response.json()['mearsument_request_id']==task['mearsument_request_id']
        assert response.json()['action']=='request_measurement'
    snapshot=client.get(path+'/status').json()
    assert snapshot['pending_measurement']['mearsument_request_id']==task['mearsument_request_id']
    saved=saved_state(service,task)
    assert not saved.get('measurement_followup_attempts')
    assert not saved['measurements']
    assert saved['interview_data']['patient_turn_count']==0
    assert saved['audit'][0]['question']==task['reason']
    assert "I don't have readings" in saved['measurement_task_purposes'][task['mearsument_request_id']]
    assert post(client,path+'/measurements',results(task)).status_code==200


@pytest.mark.parametrize('via_panel',[False,True])
def test_explicit_refusal_closes_only_the_task_and_preserves_initial_readings(setup,via_panel):
    client,service,_,path,task=missing_start(
        setup,lambda kwargs: PreIntakeReply(intent='refuse',confidence=1,reply='Understood.'),
        missing=['height_cm','weight_kg'])
    original=saved_state(service,task)['measurements']
    if via_panel:
        response=post(client,path+'/measurements',dict(mearsument_request_id=task['mearsument_request_id'],
            outcome='declined',failure_reason='Patient explicitly declined.',measurements=[]))
    else:
        response=post(client,path+'/messages',message('I do not want these measurements.'))
    assert response.status_code==200,response.text
    assert response.json()['action']=='ask_question'
    saved=saved_state(service,task)
    assert saved['pending_measurement'] is None
    assert saved['submissions'][-1]['outcome']=='declined'
    assert set(saved['submissions'][-1]['declined_metrics'])==set(task['metrics'])
    assert saved['measurements']==original
    assert saved['interview_data']['patient_turn_count']==0


@pytest.mark.parametrize('refuse',[False,True])
def test_chat_and_measurement_requests_cannot_overwrite_each_other(setup,refuse):
    entered,release=Event(),Event()
    def blocked(kwargs):
        entered.set()
        assert release.wait(5)
        return PreIntakeReply(intent='refuse' if refuse else 'other',confidence=1,
                              reply='Staff can send the readings when ready.')
    client,service,_,path,task=missing_start(setup,blocked)
    with ThreadPoolExecutor(max_workers=2) as pool:
        chat=pool.submit(post,client,path+'/messages',message('Please skip.' if refuse else 'oh i forgot that'))
        try:
            assert entered.wait(5)
            measurement=pool.submit(post,client,path+'/measurements',results(task))
        finally:
            release.set()
        assert chat.result(timeout=10).status_code==200
        response=measurement.result(timeout=10)
    saved=saved_state(service,task)
    if refuse:
        assert response.status_code==409,response.text
        assert saved['submissions'][-1]['outcome']=='declined'
        assert not saved['measurements']
    else:
        assert response.status_code==200,response.text
        assert len(saved['measurements'])==7
        assert saved['submissions'][-1]['outcome']=='completed'
    assert saved['pending_measurement'] is None
    assert saved['interview_data']['patient_turn_count']==0


def test_legacy_missing_question_gets_a_task_on_the_next_reply(setup):
    client,service,_,path,task=missing_start(
        setup,lambda kwargs: PreIntakeReply(intent='other',confidence=1,reply='Staff can help here.'))
    question_id=new_id()
    with service.store.transaction() as db:
        saved=service.store.load(db,task['consultation_id'])
        saved['pending_measurement']=None
        saved['pre_intake']['phase']='missing_question'
        saved['status']='interviewing'
        saved['current_question_id']=question_id
        saved['questions'][question_id]='Would you like onsite help?'
        service.store.save(db,saved)
    response=post(client,path+'/messages',message('okay',question_id))
    assert response.status_code==200,response.text
    assert response.json()['action']=='request_measurement'
    assert response.json()['mearsument_request_id']!=task['mearsument_request_id']
