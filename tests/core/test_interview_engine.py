"""Test the original interview and summary engine with deterministic responses and no external calls."""
import json
from threading import Event, Thread

import pytest

from core.app.contract import APIError, validate
from core.app.interview_engine import (
    InternalDifferentialCandidate,
    InternalDifferentialOutput,
    InterviewEngine,
    PendingMeasurementReply,
    StructuredOutputTelemetry,
    asks_for_diagnosis,
)
from core.app.observability import CURRENT_ACTIVITY, TRACE
from core.app.service import explicitly_declines_pending_measurement
from core.app.worker import run_once, deliver_notifications
from core.interview.baseline_interview import (
    BaselineClinicianSummary, BaselineModelDecision, BaselineSummaryOutput,
)
from core.interview.config import Settings
from core.interview.llm import LLMClient
from test_api import setup, start, post as api_post, message, reading, confirmation


FOCUSED_CLOSEOUT = 'Before I summarize, is there anything else you want to add?'


def post(client, path, body, key=None):
    """Summary/transport fixtures answer the real closeout through HTTP.

    Closeout semantics and unanswered closeout gates have dedicated tests;
    these fixtures must not bypass them by fabricating an unasked N/A update.
    """
    result = api_post(client, path, body, key)
    if (result.status_code == 200 and path.endswith('/messages')
            and result.json().get('question') == FOCUSED_CLOSEOUT):
        return api_post(client, path, message('No, nothing else.', result.json()['question_id']))
    return result


# 功能：验证结构化调用遥测只保存安全元数据，并识别同一业务操作内失败后的成功恢复。
def test_structured_output_telemetry_records_recovery_without_sensitive_text():
    telemetry = StructuredOutputTelemetry()
    trace_token = TRACE.set({'consultation_id': 'consultation-test'})
    activity_token = CURRENT_ACTIVITY.set((object(), 'consultation-test', 'operation-test'))
    try:
        telemetry.record_provider({
            'status': 'failed', 'requested_model': 'test-model',
            'output_schema': 'BaselineModelDecision', 'provider': 'test-provider',
            'error_type': 'RuntimeError', 'error_message': 'secret patient text',
        })
        telemetry.record('failed', BaselineModelDecision, RuntimeError('secret patient text'), 120.5)
        telemetry.record_provider({
            'status': 'completed', 'requested_model': 'test-model',
            'output_schema': 'BaselineModelDecision', 'provider': 'test-provider',
            'usage': {'input_tokens': 100, 'output_tokens': 20,
                      'total_tokens': 120, 'cost_usd': 0.01},
        })
        telemetry.record('completed', BaselineModelDecision, duration_ms=80.25)
    finally:
        CURRENT_ACTIVITY.reset(activity_token)
        TRACE.reset(trace_token)
    snapshot = telemetry.snapshot('consultation-test')
    assert snapshot['structured_output_attempt_count'] == 2
    assert snapshot['structured_output_success_rate'] == 50.0
    assert snapshot['automatic_recovery_count'] == 1
    assert snapshot['model_calls'][0]['error_type'] == 'RuntimeError'
    assert snapshot['token_usage']['total_tokens'] == 120
    assert snapshot['token_usage']['calls_missing_usage'] == 1
    assert snapshot['provider_usage'] == {'test-provider': 1}
    assert 'secret patient text' not in json.dumps(snapshot)


# 功能：验证服务重启后的遥测恢复不会丢失此前调用或在重复 restore 时复制记录。
def test_structured_output_telemetry_hydrates_once():
    original = StructuredOutputTelemetry()
    original.hydrate('consultation-test', {
        'model_calls': [{
            'status': 'completed', 'output_schema': 'BaselineModelDecision',
            'operation_id': 'old-operation', 'recorded_at': '2026-01-01T00:00:00Z',
            'error_type': None, 'duration_ms': 75.0,
        }],
    })
    original.hydrate('consultation-test', {'model_calls': []})
    snapshot = original.snapshot('consultation-test')
    assert snapshot['structured_output_attempt_count'] == 1
    assert snapshot['structured_output_success_rate'] == 100.0


# 功能：构造或执行 summary_output 测试辅助步骤，供相邻断言复用。
def summary_output(payload):
    corrections = [turn for turn in payload['transcript'] if turn['turn_id'].startswith('C')]
    turn_id = corrections[-1]['turn_id'] if corrections else 'P1'
    text = 'Patient reports symptoms lasting five days.' if corrections else 'Patient reports symptoms lasting three days.'
    facts = [dict(category='chief_complaint', statement='Patient reports cough.', source_turn_ids=['P1'], status='reported'),
             dict(category='history_of_present_illness', statement=text, source_turn_ids=[turn_id], status='reported',
                  corrects_source_turn_ids=['P1'] if corrections else [])]
    sections = [dict(heading='Consultation context', points=['Test intake.', 'Patient identity supplied by backend.']),
                dict(heading='Subjective - Chief concern', points=['Patient reports cough.']),
                dict(heading='Subjective - History of present illness', points=[text, 'Further details are not supplied.']),
                dict(heading='Objective', points=['See original device measurements.']),
                dict(heading='Safety and handoff', points=['Patient confirmation is pending.'])]
    return BaselineSummaryOutput(clinician_summary=BaselineClinicianSummary(
        patient_summary_points=['You reported cough.', 'You described the duration.', 'Your current concern was recorded during intake.',
                                'Your symptom duration was recorded.', 'Your cough is the chief concern in this intake.'],
        chief_concern='Cough', concise_narrative=text, physician_summary_sections=sections, facts=facts))


TRANSPORT_TARGETS = [dict(target_id='transport_detail_' + str(i), label='Transport test detail ' + str(i),
                          priority='P1', question_hint='Is this detail available?') for i in range(4)]


def scripted_summary_review(payload, response_model):
    """Transport fixture only: semantic source fidelity has separate review tests."""
    from types import SimpleNamespace
    from core.interview.baseline_interview import BaselineSummaryFact, SummaryDisplayGroup
    from core.app.summary_review import _partitions
    from core.app.summary_mapping import _patient_fact_text
    if response_model.__name__ == 'SummaryDisplayRepair':
        partitions = payload['required_partitions']
        facts = [BaselineSummaryFact.model_validate(f) for f in payload['facts']]
    else:
        source = payload['draft_facts']
        if not source:
            source = [f.model_dump(mode='json') for f in summary_output(payload).clinician_summary.facts]
        facts = [BaselineSummaryFact.model_validate(dict(f,display_id='F'+str(i+1)))
                 for i,f in enumerate(source)]
        for fact in facts:
            fact.patient_text = fact.patient_text or _patient_fact_text(fact.statement)
        partitions = _partitions(SimpleNamespace(facts=facts))
    by_key = {fact.display_id:fact for fact in facts}
    groups = [SummaryDisplayGroup(audience='physician',category=p['category'],fact_keys=p['fact_keys'],
        text=' '.join(by_key[key].statement for key in p['fact_keys'])) for p in partitions]
    if response_model.__name__ == 'SummaryDisplayRepair':
        return response_model(display_groups=groups)
    corrections = {f.corrects_profile_field:f for f in facts if f.corrects_profile_field}
    turns = [t for t in payload['transcript'] if t.get('turn_id') in payload['required_patient_turn_ids']]
    return response_model(facts=facts, display_groups=groups,safety_flags=[],
        # This transport fixture does not perform clinical segmentation; its
        # source-review fidelity is exercised by dedicated semantic fixtures.
        turn_reviews=[dict(turn_id=t['turn_id'],clauses=[
            dict(quote=t['text'],disposition='represented',category=f.category,
                information_state='uncertain' if f.status.value=='uncertain' else 'known',
                profile_field=f.corrects_profile_field,fact_keys=[f.display_id])
            for f in facts if t['turn_id'] in f.source_turn_ids]
            or [dict(quote=t['text'],disposition='non_clinical',category=None,fact_keys=[])])
            for t in turns],
        draft_fact_reviews=[dict(draft_key=d['display_id'],outcome='retained',final_fact_keys=[f.display_id],reason='Transport fixture.')
                            for d,f in zip(payload['draft_facts'],facts)],
        profile_reviews=[dict(field=field,outcome='corrected' if field in corrections else 'unchanged',
            value=corrections[field].corrected_profile_value if field in corrections else None,
            fact_keys=[corrections[field].display_id] if field in corrections else [])
            for field in payload['required_profile_fields']],
        remaining_gaps=[dict(text=text,fact_keys=[f.display_id for f in facts if f.statement==text])
                        for text in payload['draft_remaining_gaps']])


class ScriptedLLM(LLMClient):
    # 功能：初始化 ScriptedLLM 的测试或运行状态，供后续操作复用。
    def __init__(self, decisions):
        self.decisions = list(decisions)
        self.calls = []
        self.safety_calls = []

    # 功能：调用模型并按指定数据模型解析结构化输出，避免业务层处理原始模型文本。
    def generate_structured(self, *, system_prompt, user_prompt, response_model):
        payload = json.loads(user_prompt)
        from core.app.text_safety import TextSafetyOutput
        if response_model is TextSafetyOutput:
            self.safety_calls.append(payload)
            return TextSafetyOutput(findings=[], suggested_level=None, needs_clarification=False, clarification_question=None)
        self.calls.append((response_model.__name__, payload))
        if response_model.__name__ in {'SummaryEvidenceReview','SummaryDisplayRepair'}:
            return scripted_summary_review(payload,response_model)
        if response_model.__name__ == 'SummaryReplyInterpretation':
            decision = 'request_changes' if 'five days' in payload['patient_reply'] else 'confirm'
            return response_model(decision=decision)
        if response_model is BaselineSummaryOutput:
            return summary_output(payload)
        if response_model is InternalDifferentialOutput:
            return InternalDifferentialOutput(candidates=[
                InternalDifferentialCandidate(rank=1, condition_name='Condition Alpha'),
                InternalDifferentialCandidate(rank=2, condition_name='Condition Beta'),
                InternalDifferentialCandidate(rank=3, condition_name='Condition Gamma'),
            ])
        if response_model is PendingMeasurementReply:
            return PendingMeasurementReply(
                intent='other', confidence=0.95,
                reply='I have recorded that. You may complete or decline the pending measurement.',
            )
        decision = self.decisions.pop(0)
        if isinstance(decision, Exception):
            raise decision
        if decision['action'] == 'present_summary':
            decision = dict(decision, coverage_updates=[dict(target_id=target['target_id'], status='not_applicable',
                value_summary='Excluded by this focused transport fixture.', source_turn_ids=[])
                for target in payload.get('coverage_state', []) if target['status'] in ('pending', 'partial', 'conflicting')])
        if decision['action'] == 'present_summary':
            decision['coverage_updates'].extend(dict(target_id=item['target_id'], status='not_applicable',
                value_summary='Excluded by this focused transport fixture.', source_turn_ids=[]) for item in TRANSPORT_TARGETS)
            if payload.get('mode') == 'interview' and payload.get('last_question_target_id') != 'final_additional_concerns':
                self.decisions.insert(0, dict(action='present_summary'))
                decision.update(action='ask', next_question=FOCUSED_CLOSEOUT,
                    next_target_id='final_additional_concerns',
                    asked_target_ids=['final_additional_concerns'])
            elif payload.get('mode') == 'interview':
                decision['final_concerns_response'] = 'no_additional_concerns'
        return BaselineModelDecision.model_validate(dict(decision, background_completeness_audit_completed=True, new_coverage_targets=TRANSPORT_TARGETS))


# 功能：按需创建或返回原问诊引擎，允许接口适配层注入共享的无会话引擎。
def engine(decisions):
    llm = ScriptedLLM(decisions)
    return InterviewEngine(llm, Settings(_env_file=None)), llm


def test_front_safety_reply_is_not_mistaken_for_final_concerns_confirmation(setup):
    client,service,_,_=setup
    service.engine,llm=engine([dict(action='present_summary')])
    path,opening=start(client)
    closing=api_post(client,path+'/messages',message('Cough.',opening['question_id']))
    assert closing.json()['question']==FOCUSED_CLOSEOUT
    original_screen=service.engine.screen_text
    service.engine.screen_text=lambda state,session: dict(
        action='ask_question',question='Is the new symptom severe right now?',
        safety_clarification=True,safety_rule_ids=['synthetic_safety_rule'])
    interrupted=api_post(client,path+'/messages',
        message('I also have another symptom.',closing.json()['question_id']))
    assert interrupted.json()['question']=='Is the new symptom severe right now?'
    with service.store.read() as db:
        saved=service.store.load(db,path.split('/')[-1])
    assert saved['interview_data']['last_question_target_id'] is None
    assert saved['interview_data']['coverage_audit_log'][-1]['question_origin']=='front_safety'
    service.engine.screen_text=original_screen
    # "No" answers the safety question, not the interrupted closing invitation.
    followup=api_post(client,path+'/messages',message('No.',interrupted.json()['question_id']))
    assert followup.json()['question']==FOCUSED_CLOSEOUT
    assert followup.json()['status']=='interviewing'


ASK = dict(action='ask', acknowledgement='Thank you.', next_question='When did it start?',
           next_target_id='current_problem_onset', asked_target_ids=['current_problem_onset'])
SUMMARY = dict(action='present_summary')
MEASURE = dict(action='request_measurement', acknowledgement='Thank you.',
               device_request=dict(device='blood_pressure_monitor', requested_measurement='blood pressure',
                                   patient_instruction='Please measure your blood pressure.'))


@pytest.mark.parametrize('needs_repair', [False, True])
def test_audience_selection_persists_without_removing_unknown_facts(setup, monkeypatch, needs_repair):
    from core.interview.baseline_interview import BaselineSummaryFact
    original_builder = summary_output
    def annotated(payload):
        output = original_builder(payload)
        summary = output.clinician_summary
        for category, text, role in [
            ('past_medical_history', 'Remote surgery details unknown.', 'routine_gap'),
            ('medications', 'Medicine dose unknown.', 'important_gap'),
            ('history_of_present_illness', 'Breathing status is unclear.', 'safety_gap')]:
            summary.facts.append(BaselineSummaryFact(category=category, statement=text,
                status='uncertain', source_turn_ids=['P1'], display_role=role))
            summary.unresolved_information.append(text)
        summary.routine_information_gaps = ['Remote surgery details unknown.']
        summary.safety_flags = ['Breathing status is unclear.']
        if needs_repair:
            summary.facts.append(BaselineSummaryFact(category='invalid_category', statement='Repair fixture.',
                status='reported', source_turn_ids=['P1']))
        return output
    monkeypatch.setattr(__name__ + '.summary_output', annotated)
    client, service, received, _ = setup
    service.engine, _ = engine([SUMMARY])
    path, opening = start(client)
    result = post(client, path + '/messages', message(
        'Cough for three days; I cannot recall surgery or my dose and I am unsure about breathing.',
        opening['question_id']))
    assert result.json()['status'] == 'summary_generating'
    run_once(service)
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    preview = state['summary_history'][-1]
    patient = preview['patient_confirmation_text']
    assert 'surgery details' not in patient and 'Medicine dose unknown.' not in patient
    assert 'Breathing status is unclear.' in patient
    content = preview['content']
    if state['interview_data']['summary_fact_review']['status'] == 'verified':
        assert 'Remote surgery details unknown.' not in content['outstanding_questions']
    else:
        assert 'Remote surgery details unknown.' in content['outstanding_questions']
    assert any(f['value'] == 'Remote surgery details unknown.' and f['status'] == 'unknown'
               and f['source_refs'] for f in content['facts'])
    assert state['interview_data']['summary_display_policy']['routine_gap_fact_ids']
    assert any(f['display_role']=='routine_gap' and f['statement']=='Remote surgery details unknown.'
               for f in state['interview_data']['current_summary']['facts'])
    assert post(client, path + '/summary-confirmations', confirmation(preview)).status_code == 202
    physician = client.get(path + '/physician_summary').json()['physician_summary_text']
    assert 'surgery details' not in physician
    assert physician.count('Medicine dose unknown.') == 1
    assert physician.count('Breathing status is unclear.') == 1


@pytest.mark.parametrize('text', [
    "I don't want to measure it.",
    'I dont want to measure it.',
    'I do not want this measurement.',
    'I would rather not do that.',
])
def test_natural_measurement_refusal_variants(text):
    assert explicitly_declines_pending_measurement(text)


def test_relevance_question_is_not_a_measurement_refusal():
    assert not explicitly_declines_pending_measurement('Is that related to my face?')


def test_hidden_differential_contains_only_internal_ranked_candidates():
    interview_engine, _ = engine([])
    factual = summary_output({'transcript': [], 'patient_context': {'previous_api_facts': []}})
    state = {
        'consultation_id': 'internal-differential-test',
        'interview_data': {
            'current_summary': factual.clinician_summary.model_dump(mode='json'),
            'safety_flags': [],
        },
        'measurements': [],
    }
    result = interview_engine.internal_differential(state)
    assert result['visibility'] == 'internal_only'
    assert result['not_for_clinical_use'] is True
    assert [item['rank'] for item in result['candidates']] == [1, 2, 3]
    assert set(result) == {
        'status', 'visibility', 'not_for_clinical_use', 'model',
        'provider_adapter', 'prompt_version', 'candidates'
    }


@pytest.mark.parametrize('text', [
    'What disease do I have?',
    'What is my diagnosis?',
    'Can you diagnose me?',
    'What do you think this is?',
    'Could this be acne?',
    'Do you think I have asthma?',
])
def test_diagnosis_requests_are_detected(text):
    assert asks_for_diagnosis(text)


@pytest.mark.parametrize('text', [
    'I was diagnosed with asthma in 2024.',
    'My doctor diagnosed a UTI last year.',
    'Is this measurement related to my face?',
])
def test_reported_history_is_not_mistaken_for_a_diagnosis_request(text):
    assert not asks_for_diagnosis(text)


# 功能：测试：验证 original_model_flow_revision_and_provenance 场景的行为和回归结果。
def test_original_model_flow_revision_and_provenance(setup):
    client, service, received, _ = setup
    service.engine, llm = engine([ASK, SUMMARY])
    generate = llm.generate_structured

    # 功能：模拟供应商返回真实模型名和 token 用量，验证正式响应仍使用原有采集路径。
    def report_usage(**kwargs):
        service.engine.model_telemetry.record_provider(dict(
            requested_model='test-model', response_model='test-model-build', provider='test-provider',
            usage={'input_tokens': 40, 'output_tokens': 10, 'total_tokens': 50}))
        return generate(**kwargs)

    llm.generate_structured = report_usage
    path, first = start(client)
    assert 'health problem' in first['question']
    assert first['telemetry']['model_used'] is False
    one = post(client, path + '/messages', message('Cough for three days.', first['question_id']))
    assert one.json()['question'] == 'Thank you. When did it start?'
    telemetry = one.json()['telemetry']
    validate('RuntimeTelemetry', telemetry)
    assert telemetry['request_id'] == one.headers['X-Request-ID']
    assert telemetry['model_used'] is True
    assert [call['purpose'] for call in telemetry['model_calls']] == ['safety_screen', 'next_question']
    assert all(call['total_tokens'] == 50 and call['model'] == 'test-model-build' for call in telemetry['model_calls'])
    assert all(0 <= call['response_ms'] <= telemetry['ai_processing_ms'] for call in telemetry['model_calls'])
    assert len({call['prompt_version'] for call in telemetry['model_calls']}) == 2
    response = post(client, path + '/messages', message('Three days ago.', one.json()['question_id']))
    assert response.json()['status'] == 'summary_generating'
    assert all(name != 'BaselineSummaryOutput' for name, _ in llm.calls)
    run_once(service)
    validate('PatientSummaryPreview', received[-1][1])
    summary_metrics = received[-1][1]['telemetry']
    assert summary_metrics['request_id'] == response.headers['X-Request-ID']
    assert summary_metrics['operation_id'] != response.json()['telemetry']['operation_id']
    summary_purposes = [call['purpose'] for call in summary_metrics['model_calls']]
    assert summary_purposes[0] == 'summary_evidence_review'
    assert set(summary_purposes) <= {'summary_evidence_review', 'summary_display_repair', 'summary_patient_display'}
    assert 'content' not in received[-1][1]
    assert received[-1][1]['patient_confirmation_text'].lower().startswith('symptoms:\n\n- cough.')
    assert 'symptoms lasting three days.' in received[-1][1]['patient_confirmation_text'].lower()
    assert '\n\nMeasurements:\n\n- Your recorded measurements were:' in received[-1][1]['patient_confirmation_text']
    with service.store.read() as db:
        stored = service.store.load(db, path.split('/')[-1])
    preview = stored['summary_history'][-1]
    assert stored.get('internal_differential') is None
    assert not any(name == 'InternalDifferentialOutput' for name, _ in llm.calls)
    assert 'physician_summary' not in preview['content']
    assert 'Condition Alpha' not in json.dumps(preview)
    assert 'internal_differential' not in client.get(path + '/status').json()
    old_hpi = preview['content']['subjective']['history_of_present_illness'][0]['fact_ids'][0]
    assert preview['content']['facts'][0]['source_refs'][0]['kind'] == 'patient_message'
    assert preview['content']['facts'][0]['source_refs'][0]['source_id'] != 'P1'
    feedback = post(client, path + '/summary-confirmations', confirmation(preview, 'request_changes'))
    assert feedback.status_code == 202
    assert [call['purpose'] for call in feedback.json()['telemetry']['model_calls']] == ['summary_feedback']
    run_once(service)
    with service.store.read() as db:
        revised = service.store.load(db, path.split('/')[-1])['summary_history'][-1]
    new_hpi_id = revised['content']['subjective']['history_of_present_illness'][0]['fact_ids'][0]
    new_hpi = next(fact for fact in revised['content']['facts'] if fact['fact_id'] == new_hpi_id)
    assert new_hpi['supersedes_fact_id'] == old_hpi
    assert new_hpi['source_refs'][0]['kind'] == 'patient_correction'
    assert any(fact['fact_id'] == old_hpi for fact in revised['content']['facts'])
    assert post(client, path + '/summary-confirmations', confirmation(revised)).json()['status'] == 'completed'


# 功能：测试：验证 original_engine_resume_and_retry_rollback 场景的行为和回归结果。
def test_original_engine_resume_and_retry_rollback(setup):
    client, service, _, _ = setup
    service.engine, llm = engine([RuntimeError('upstream timeout'), ASK])
    path, first = start(client)
    body = message('Cough for three days.', first['question_id'])
    failed = post(client, path + '/messages', body)
    assert failed.status_code == 503
    failed_metrics = failed.json()['telemetry']
    validate('RuntimeTelemetry', failed_metrics)
    assert failed_metrics['model_used'] is True
    assert failed_metrics['model_calls'][-1]['outcome'] == 'failed'
    assert failed_metrics['model_calls'][-1]['error_type'] == 'RuntimeError'
    assert 'upstream timeout' not in failed.text
    response = post(client, path + '/messages', body)
    assert response.status_code == 200
    # A failed call must not duplicate input or evidence; a fresh engine can still restore P1.
    service.engine, llm = engine([SUMMARY])
    response = post(client, path + '/messages', message('It started three days ago.', response.json()['question_id']))
    assert response.json()['action'] == 'generate_summary'
    transcript = llm.calls[0][1]['recent_transcript']
    assert len([turn for turn in transcript if turn['speaker'] == 'patient']) == 2
    assert next(turn for turn in transcript if turn['speaker'] == 'patient')['turn_id'] == 'P1'


# 功能：测试：验证 original_measurement_repeat_and_l2_notice 场景的行为和回归结果。
def test_original_measurement_repeat_and_l2_notice(setup):
    client, service, received, _ = setup
    service.engine, llm = engine([MEASURE, ASK])
    path, first = start(client)
    task = post(client, path + '/messages', message('Cough.', first['question_id'])).json()
    assert task['metrics'] == ['bp_systolic', 'bp_diastolic']
    readings = [reading('bp_systolic', 145, 'mmHg'), reading('bp_diastolic', 95, 'mmHg')]
    for item in readings:
        item['measured_at'] = readings[0]['measured_at']
    body = dict(mearsument_request_id=task['mearsument_request_id'], outcome='completed', failure_reason=None, measurements=readings)
    repeat = post(client, path + '/measurements', body)
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()['repeat_of_request_id'] == task['mearsument_request_id']
    # Supplementary messages receive a visible reply while preserving the same repeat task.
    response = post(client, path + '/messages', message('I am still here.'))
    assert response.status_code == 200, response.text
    assert response.json()['action'] == 'request_measurement'
    assert response.json()['mearsument_request_id'] == repeat.json()['mearsument_request_id']
    assert 'recorded' in response.json()['reason']
    assert client.get(path + '/status').json()['status'] == 'waiting_measurement'
    repeated = [reading(item['metric'], item['value'], item['unit'], item['measurement_id']) for item in readings]
    for item in repeated:
        item['measured_at'] = repeated[0]['measured_at']
    body = dict(mearsument_request_id=repeat.json()['mearsument_request_id'], outcome='completed', failure_reason=None, measurements=repeated)
    response = post(client, path + '/measurements', body)
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'interviewing'
    run_once(service)
    alert = received[-1][1]
    assert alert['level'] == 'L2'
    assert 'action' not in alert
    assert alert['status'] == 'interviewing'
    assert len(llm.calls) == 3


def test_pending_measurement_explanation_and_natural_language_refusal(setup):
    client, service, _, _ = setup
    service.engine, llm = engine([MEASURE, ASK])
    path, first = start(client)
    task = post(client, path + '/messages', message('I have a facial lump.', first['question_id'])).json()

    explanation = post(client, path + '/messages', message('Is that related to my face?'))
    assert explanation.status_code == 200, explanation.text
    assert explanation.json()['action'] == 'request_measurement'
    assert explanation.json()['mearsument_request_id'] == task['mearsument_request_id']
    assert 'may not be directly related' in explanation.json()['reason']
    assert 'decline' in explanation.json()['reason']
    assert len(llm.calls) == 1

    refusal = post(client, path + '/messages', message("I don't want to measure it."))
    assert refusal.status_code == 200, refusal.text
    assert refusal.json()['action'] == 'ask_question'
    assert refusal.json()['status'] == 'interviewing'
    with service.store.read() as db:
        state = service.store.load(db, path.split('/')[-1])
    assert state['pending_measurement'] is None
    assert state['submissions'][-1]['outcome'] == 'declined'
    assert state['submissions'][-1]['measurements'] == []


# 功能：测试：验证 critical_measurement_alert_without_model_or_task 场景的行为和回归结果。
def test_critical_measurement_alert_without_model_or_task(setup):
    client, service, received, _ = setup
    service.engine, llm = engine([])
    path, _ = start(client)
    body = dict(mearsument_request_id=None, outcome='completed', failure_reason=None,
                measurements=[reading('spo2', 90, '%')])
    response = post(client, path + '/measurements', body)
    assert response.status_code == 200, response.text
    assert response.json()['action'] == 'enter_alert'
    deliver_notifications(service)
    alert = received[-1][1]
    assert alert['level'] == 'L3'
    assert alert['requires_immediate_action'] is False
    assert alert['alert_sources'][0]['mearsument_request_id'] is None
    assert not llm.calls


# 功能：测试：验证 original_message_red_flag_precedes_model 场景的行为和回归结果。
def test_original_message_red_flag_precedes_model(setup):
    client, service, received, _ = setup
    service.engine, llm = engine([])
    path, first = start(client)
    response = post(client, path + '/messages', message('I am struggling to breathe.', first['question_id']))
    assert response.status_code == 200
    assert response.json()['status'] == 'escalated'
    deliver_notifications(service)
    assert received[-1][1]['alert_sources'][0]['type'] == 'patient_message'
    assert not llm.calls


# 功能：测试：验证 model_escalation_without_rule_trigger_is_review_only 场景的行为和回归结果。
def test_model_escalation_without_rule_trigger_is_review_only(setup):
    client, service, _, _ = setup
    service.engine, llm = engine([dict(action='escalate', safety_flags=['Model concern.'])])
    path, first = start(client)
    response = post(client, path + '/messages', message('Some concern.', first['question_id']))
    assert response.status_code == 200
    assert response.json()['action'] == 'ask_question'
    assert client.get(path + '/status').json()['safety']['level'] is None
    with service.store.read() as db:
        assert service.store.load(db, path.split('/')[-1])['interview_data']['review_required'] is True


# 功能：无效总结来源只修复影响的事实，不把整份总结降级为转录副本。
def test_invented_summary_source_is_removed_by_fact_level_repair(setup):
    client, service, received, _ = setup
    service.engine, llm = engine([SUMMARY])
    path, first = start(client)
    post(client, path + '/messages', message('Cough.', first['question_id']))
    original = llm.generate_structured

    # 功能：构造或执行 bad_summary 测试辅助步骤，供相邻断言复用。
    def bad_summary(**kwargs):
        output = original(**kwargs)
        if isinstance(output, BaselineSummaryOutput):
            output.clinician_summary.facts[0].source_turn_ids = ['invented-source']
        elif type(output).__name__ == 'SummaryEvidenceReview':
            output.facts[0].source_turn_ids = ['invented-source']
        return output

    llm.generate_structured = bad_summary
    run_once(service)
    assert received
    with service.store.read() as db:
        preview = service.store.load(db, path.split('/')[-1])['summary_history'][-1]
    assert all(ref['source_id'] != 'invented-source' for fact in preview['content']['facts'] for ref in fact['source_refs'])
    warnings = preview['content']['outstanding_questions']
    assert any('fact-level repair' in warning.lower() for warning in warnings)
    assert not any('transcript-based fallback' in warning.lower() for warning in warnings)
    assert client.get(path + '/status').json()['status'] == 'summary_pending_confirmation'


# 功能：测试：验证 close_during_slow_summary_discards_output 场景的行为和回归结果。
def test_close_during_slow_summary_discards_output(setup):
    client, service, received, _ = setup
    service.engine, llm = engine([SUMMARY])
    path, first = start(client)
    post(client, path + '/messages', message('Cough.', first['question_id']))
    entered = Event()
    release = Event()
    original = service.engine.summary

    # 功能：构造或执行 slow_summary 测试辅助步骤，供相邻断言复用。
    def slow_summary(state):
        entered.set()
        assert release.wait(5)
        return original(state)

    service.engine.summary = slow_summary
    thread = Thread(target=service.generate_summaries)
    thread.start()
    try:
        assert entered.wait(5)
        assert post(client, path + '/close', {'reason': 'consent_withdrawn'}).status_code == 200
    finally:
        release.set()
        thread.join(5)
    assert not thread.is_alive()
    assert client.get(path + '/status').json()['status'] == 'cancelled'
    assert not received
    with service.store.transaction() as db:
        assert db.execute('SELECT count(*) FROM outbox').fetchone()[0] == 0
