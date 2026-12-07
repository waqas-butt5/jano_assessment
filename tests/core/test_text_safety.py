"""Exercise rule/model safety decisions and durable HTTP actions without paid models."""
import json

# Dataset-driven multi-case fixtures remain in the development repo; this
# release retains focused unit tests and only the Case 3 demonstration.

import pytest

from core.app.text_safety import TextSafetyOutput
from core.app.worker import deliver_notifications
from core.interview.clinical_safety import RedFlagEngine, SafetyAction
from test_api import assert_idempotent_reply, setup, start, post, message, reading
from test_interview_engine import engine, ASK
from test_initial_context_measurements import baseline_context, attach_context


# 功能：逐条验证已有明确阳性可被本地规则拦截，且等级对应已有临床规则。


# 功能：验证阴性对照和初次模糊描述不会被本地组合规则贸然升级。


# 功能：验证死字、死亡恐惧和第三人称叙述本身不是本地急症触发条件。
@pytest.mark.parametrize('text', ['I am afraid I might die.', 'My father died last year.',
    'I do not want to die.', 'I have no tongue swelling or trouble breathing.',
    'I deny chest pain, sweating, or shortness of breath.',
    'Last year I had severe chest pain and sweating.',
    'My father had severe chest pain years ago.'])
def test_local_denials_and_ordinary_words(text):
    assert RedFlagEngine().assess_message(text, {'age': 40}).action == SafetyAction.ACCEPT


# 功能：装配可控安全筛查输出，普通问答仍复用现有模型替身。
def screened_engine(outputs):
    interview, llm = engine([ASK] * 10)
    original = llm.generate_structured
    outputs = iter(outputs)
    llm.screen_payloads = []

    # 功能：仅替换安全筛查调用，允许模拟故障、错误证据和不同安全动作。
    def generate(**kwargs):
        if kwargs['response_model'] is TextSafetyOutput:
            llm.screen_payloads.append(json.loads(kwargs['user_prompt']))
            output = next(outputs)
            if isinstance(output, Exception):
                raise output
            return TextSafetyOutput.model_validate(output)
        return original(**kwargs)

    llm.generate_structured = generate
    return interview, llm


# 功能：生成引用患者原话的结构化安全发现，避免模型测试绕过证据检查。
def screen(rule, text, turn='P1', level='L3'):
    requirement = RedFlagEngine().evidence_requirements['rules'].get(rule)
    if requirement:
        groups = requirement['level_requirements'].get(level) or next(iter(requirement['level_requirements'].values()))
        ids = groups[0]
    else:
        ids = ['trigger_evidence']
    evidence = [dict(turn_id=turn, quote=text)]
    conditions = [dict(condition_id=name, presence='present', evidence=evidence) for name in ids]
    return dict(findings=[dict(rule_id=rule, presence='present', temporality='current', subject='patient',
        evidence=evidence, evidence_status='sufficient', conditions=conditions, missing_conditions=[])], suggested_level=level,
        needs_clarification=False, clarification_question=None)



# 功能：验证模型故障时明确红旗不调用模型也能投递警报及规则来源。
def test_local_alert_bypasses_unavailable_model(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    service.engine, llm = screened_engine([TimeoutError()])
    path, first = start(client)
    response = post(client, path + '/messages', message('My tongue is swelling and breathing is difficult.', first['question_id']))
    result = response.json()
    assert result['status'] == 'escalated' and result['level'] == 'L4'
    assert result['safety_origin'] == 'local_rule' and 'RF014' in result['matched_rule_ids']
    assert not llm.calls
    deliver_notifications(service)
    assert received[-1][1]['matched_rule_ids'] == result['matched_rule_ids']


# 功能：验证模型同义表达判断直接进入L3警报，不受普通必问或总结门槛阻挡。
def test_model_screen_escalates_before_intake(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    text = 'Everything in my right eye suddenly went black.'
    service.engine, llm = screened_engine([screen('RF022', text)])
    path, first = start(client)
    result = post(client, path + '/messages', message(text, first['question_id'])).json()
    assert result['level'] == 'L3' and result['safety_origin'] == 'model_screen'
    assert not llm.calls
    deliver_notifications(service)
    assert received[-1][1]['alert_sources'][0]['message_id']
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    assert state['escalation_summary_status'] == 'pending'


# 功能：验证超时或伪造证据导致持久化暂停，不能继续普通问答或误判为L3/L4。
@pytest.mark.parametrize('output', [TimeoutError(), screen('RF022', 'Invented patient statement.'),
    screen('NOT_A_RULE', 'My eye hurts.'), screen('RF022', 'My eye hurts.', level='L4')])
def test_unavailable_or_invalid_screen_continues_degraded(setup, output):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    # RF022 allows L3-L4, so use a rule requiring L4 to test unsupported L3.
    if isinstance(output, dict) and output['suggested_level'] == 'L4':
        output = screen('RF001', 'My eye hurts.', level='L3')
    service.engine, llm = screened_engine([output, output])
    path, first = start(client)
    response = post(client, path + '/messages', message('My eye hurts.', first['question_id']))
    assert response.status_code == 200
    assert response.json()['status'] == 'interviewing'
    assert client.get(path + '/status').json()['safety']['level'] is None
    assert not received and llm.calls
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    assert state['messages'][0]['text'] == 'My eye hurts.'
    assert state['safety_checks'][-1]['status'] == 'unavailable'

    assert len(state['safety_checks'][0]['attempts']) == 2
    assert state['unavailable_safety_checks'][0]['status'] == 'unavailable'


# 功能：验证安全追问后结合前后两轮证据升级，警报关联两条原始患者消息。
def test_model_multiturn_clarification_and_evidence(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    one, two = 'My eye is behaving strangely.', 'Everything is now dark on that side.'
    unclear = dict(findings=[], suggested_level=None, needs_clarification=True,
                   clarification_question='Has your vision suddenly become reduced or absent?')
    positive = screen('RF022', two, turn='P2')
    positive['findings'][0]['evidence'].append(dict(turn_id='P1', quote=one))
    service.engine, llm = screened_engine([unclear, positive])
    path, first = start(client)
    first_body = message(one, first['question_id'])
    question = post(client, path + '/messages', first_body).json()
    assert question['action'] == 'ask_question' and not llm.calls
    second_body = message(two, question['question_id'])
    result = post(client, path + '/messages', second_body).json()
    assert result['status'] == 'escalated'
    deliver_notifications(service)
    assert {s['message_id'] for s in received[-1][1]['alert_sources']} == {first_body['message_id'], second_body['message_id']}


# 功能：验证问诊中追加危急测量仍直接走数值规则，不等待文本安全模型。
def test_additional_critical_measurement_while_model_unavailable(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    service.engine, llm = screened_engine([TimeoutError()])
    path, first = start(client)
    post(client, path + '/messages', message('I feel unwell.', first['question_id']))
    result = post(client, path + '/measurements', dict(mearsument_request_id=None, outcome='completed',
        failure_reason=None, measurements=[reading('spo2', 80, '%')])).json()
    assert result['status'] == 'escalated' and result['level'] == 'L3'
    assert result['safety_origin'] == 'measurement_rule'
    assert llm.calls


# 功能：验证暂停响应幂等重放，补发新事件后重新筛查完整保留对话并恢复问诊。
def test_degraded_retry_uses_new_event_and_preserves_history(setup):
    client, service, _, _ = setup
    attach_context(service, baseline_context())
    clear = dict(findings=[], suggested_level=None, needs_clarification=False, clarification_question=None)
    service.engine, llm = screened_engine([TimeoutError(), TimeoutError(), clear])
    path, first = start(client)
    body = message('My eye feels unusual.', first['question_id'])
    paused = post(client, path + '/messages', body, 'screen-retry-test')
    assert paused.json()['status'] == 'interviewing'
    assert_idempotent_reply(paused, post(client, path + '/messages', body, 'screen-retry-test'))
    resumed = post(client, path + '/messages', message('I can see normally now.', paused.json()['question_id']))
    assert resumed.json()['status'] == 'interviewing'
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    assert len(state['messages']) == 2
    assert state['safety_checks'][0]['status'] == 'unavailable'


# 功能：验证暂停期间正常测量不恢复问诊，异常读数的复测任务仍被保留。
def test_degraded_measurements_retain_repeat_task(setup):
    client, service, _, _ = setup
    attach_context(service, baseline_context())
    service.engine, llm = screened_engine([TimeoutError()])
    path, first = start(client)
    post(client, path + '/messages', message('My eye feels unusual.', first['question_id']))
    bp = [reading('bp_systolic', 145, 'mmHg'), reading('bp_diastolic', 95, 'mmHg')]
    bp[1]['measured_at'] = bp[0]['measured_at']
    response = post(client, path + '/measurements', dict(mearsument_request_id=None, outcome='completed',
        failure_reason=None, measurements=bp))
    assert response.json()['status'] == 'waiting_measurement'
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    assert state['pending_measurement']['metrics'] == ['bp_systolic', 'bp_diastolic']
    assert len(state['measurements']) == 9
    assert llm.calls


# 功能：验证L3与需要澄清同时返回时优先追问，补充明确危险后再真正升级。
@pytest.mark.parametrize('rule,text,question', [
    ('RF006', 'My breathing feels much worse now.', RedFlagEngine().evidence_requirements['rules']['RF006']['clarification_question']),
    ('RF035', 'Sometimes I feel like it would be easier not to be here.', 'Do you have an intention or a plan to harm yourself?')])
def test_l3_clarification_precedes_escalation(setup, rule, text, question):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    output = screen(rule, text, level='L3')
    output.update(needs_clarification=True, clarification_question=question)
    output['findings'][0].update(evidence_status='needs_clarification', conditions=[])
    service.engine, llm = screened_engine([output])
    path, first = start(client)
    response = post(client, path + '/messages', message(text, first['question_id']))
    assert response.json()['action'] == 'ask_question'
    assert response.json()['question'] == question
    assert response.json()['status'] == 'interviewing'
    deliver_notifications(service)
    assert not received and not llm.calls
    danger = ('I am struggling to breathe and cannot speak in full sentences.' if rule == 'RF006'
              else 'I plan to kill myself tonight and have the tablets ready.')
    result = post(client, path + '/messages', message(danger, response.json()['question_id'])).json()
    assert result['status'] == 'escalated' and result['level'] == 'L4'
    deliver_notifications(service)
    assert received[-1][1]['level'] == 'L4'


# 功能：验证模型同时返回明确L4与澄清标记时仍立即报警，不延迟已成立的紧急动作。
def test_supported_l4_is_not_delayed_by_clarification_flag(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    text = 'The heart discomfort spreads into my jaw and I am drenched in sweat.'
    output = screen('RF001', text, level='L4')
    output.update(needs_clarification=True, clarification_question='When did it start?')
    service.engine, llm = screened_engine([output])
    path, first = start(client)
    result = post(client, path + '/messages', message(text, first['question_id'])).json()
    assert result['status'] == 'escalated' and result['level'] == 'L4'
    assert result['safety_origin'] == 'model_screen'
    assert not llm.calls




# 功能：复用十个失败场景验证证据不足优先追问，即使模型暂定L4且未置澄清标记。


# 功能：即使模型自报证据充分，缺少规则所需的阳性条件仍不能直接升级。
def test_sufficient_label_cannot_bypass_missing_conditions(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    text = 'The dizziness suddenly became severe and one side feels strange.'
    output = screen('RF007', text, level='L4')
    output['findings'][0].update(conditions=[], missing_conditions=[])
    service.engine, llm = screened_engine([output])
    path, first = start(client)
    result = post(client, path + '/messages', message(text, first['question_id'])).json()
    assert result['action'] == 'ask_question'
    deliver_notifications(service)
    assert not received and not llm.calls
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    review = state['safety_checks'][-1]['evidence_review'][0]
    assert review['evidence_status'] == 'needs_clarification'
    assert review['missing_conditions']


# 功能：关键条件明确被否认时允许继续问诊，不把未知或否定混成阳性。
def test_explicit_negative_conditions_allow_intake(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    text = 'I have no weakness, facial droop, speech change, vision loss or balance problems.'
    output = screen('RF007', text, level='L4')
    finding = output['findings'][0]
    finding.update(presence='absent', evidence_status='not_met')
    output['suggested_level'] = None
    for condition in finding['conditions']:
        condition['presence'] = 'absent'
    service.engine, _ = screened_engine([output])
    path, first = start(client)
    result = post(client, path + '/messages', message(text, first['question_id'])).json()
    assert result['status'] == 'interviewing' and result['action'] == 'ask_question'
    deliver_notifications(service)
    assert not received


# 功能：无证据的条件陈述被拒绝时保存原模型输出及明确拒绝原因，便于排查。
def test_missing_condition_evidence_becomes_unknown(setup):
    client, service, _, _ = setup
    attach_context(service, baseline_context())
    output = screen('RF022', 'My eye is unusual.')
    output['findings'][0]['conditions'][0]['evidence'] = []
    service.engine, _ = screened_engine([output])
    path, first = start(client)
    result = post(client, path + '/messages', message('My eye is unusual.', first['question_id'])).json()
    assert result['action'] == 'ask_question'
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    check = state['safety_checks'][-1]
    assert check['status'] == 'completed'
    assert check['evidence_review'][0]['missing_conditions']


# 功能：时间或描述对象未知时不能把风险当作未满足，应先澄清。
@pytest.mark.parametrize('field', ['temporality', 'subject'])
def test_unknown_context_is_not_a_negative_screen(setup, field):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    text = 'Everything in the right eye went black.'
    output = screen('RF022', text)
    output['findings'][0][field] = 'unknown'
    service.engine, _ = screened_engine([output])
    path, first = start(client)
    result = post(client, path + '/messages', message(text, first['question_id'])).json()
    assert result['action'] == 'ask_question' and result['status'] == 'interviewing'
    deliver_notifications(service)
    assert not received


# 功能：一次追问仍未知时继续普通问诊，保留候选风险并传入后续完整上下文。
def test_rf006_unresolved_evidence_advances_topic_without_escalation(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    first_text, second_text = 'My breathing feels worse.', 'I am not sure how to describe it.'
    first_output = screen('RF006', first_text, level='L3')
    first_output['findings'][0].update(evidence_status='needs_clarification', conditions=[], missing_conditions=['characterized_breathlessness'])
    second_output = screen('RF006', second_text, turn='P2', level='L3')
    second_output['findings'][0].update(evidence_status='needs_clarification', conditions=[], missing_conditions=['characterized_breathlessness'])
    service.engine, _ = screened_engine([first_output, second_output])
    path, first = start(client)
    question = post(client, path + '/messages', message(first_text, first['question_id'])).json()
    result = post(client, path + '/messages', message(second_text, question['question_id'])).json()
    assert result['status'] == 'interviewing'
    deliver_notifications(service)
    assert not received
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    assert state['safety_clarification_topics']['RF006'] == ['baseline', 'exertion']
    assert state['unresolved_safety_concerns']['RF006']['status'] == 'unknown'
    payload = service.engine.model.llm.client.screen_payloads[-1]
    dialogue = [(turn['speaker'], turn['text']) for turn in payload['transcript'] if turn['speaker'] in ('patient', 'assistant')]
    assert ('patient', first_text) in dialogue
    assert ('assistant', question['question']) in dialogue
    assert dialogue[-1] == ('patient', second_text)
    assert payload['pending_safety_rule_ids'] == ['RF006']
    assert payload['patient_context']['patient']['age'] == 42
    assert len(payload['patient_context']['initial_measurements']['measurements']) == 7
    # 未确认不等于排除；后续出现明确危险描述仍立即升级。
    result = post(client, path + '/messages', message(
        'I am struggling to breathe and cannot speak in full sentences.', result['question_id'])).json()
    assert result['status'] == 'escalated' and result['level'] == 'L4'


# 功能：模型不能在下一轮省略之前尚未解决的风险并继续普通问诊。
def test_pending_rule_cannot_be_silently_dropped(setup):
    client, service, _, _ = setup
    attach_context(service, baseline_context())
    output = screen('RF006', 'My breathing feels worse.')
    output['findings'][0].update(evidence_status='needs_clarification', conditions=[], missing_conditions=['characterized_breathlessness'])
    clear = dict(findings=[], suggested_level=None, needs_clarification=False, clarification_question=None)
    service.engine, _ = screened_engine([output, clear, clear])
    path, first = start(client)
    question = post(client, path + '/messages', message('My breathing feels worse.', first['question_id'])).json()
    result = post(client, path + '/messages', message('I do not know.', question['question_id'])).json()
    assert result['status'] == 'interviewing'
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    assert 'RF006' in state['unresolved_safety_concerns']
    assert state['safety_checks'][-1]['status'] == 'unavailable'


# 功能：分别验证设备证据，并确保正常测量不能否定患者明确报告的危险症状。
def test_device_evidence_cannot_negate_patient_danger():
    from core.app.text_safety import validate_screen
    text = 'He is difficult to wake and has not urinated today.'
    output = screen('RF031', text)
    output['findings'][0]['conditions'].append(dict(condition_id='emergency_instability', presence='absent',
        evidence=[dict(turn_id='M1', quote='oxygen_saturation: 99')]))
    transcript = [dict(turn_id='P1', speaker='patient', text=text),
        dict(turn_id='M1', speaker='device', measurements={'oxygen_saturation': 99})]
    decision = validate_screen(TextSafetyOutput.model_validate(output), transcript, RedFlagEngine(), {'age': 13})
    assert decision['action'] == 'enter_alert' and decision['level'] == 'L3'


# 功能：设备读数必须与真实轮次一致，伪造数值不能被接受。
def test_fabricated_device_evidence_is_rejected():
    from core.app.text_safety import validate_measurement_quotes, SymptomEvidence, SafetyEvidenceError
    with pytest.raises(SafetyEvidenceError, match='device record'):
        validate_measurement_quotes([SymptomEvidence(turn_id='M1', quote='oxygen_saturation: 80')],
            {'M1': {'measurements': {'oxygen_saturation': 99}}})


# 功能：固定条件名只能使用原始枚举，附加解释或自创后缀均不合法。
@pytest.mark.parametrize('name', ['trigger_evidence_back_pain', 'trigger_evidence: explanation'])
def test_condition_names_remain_exact(name):
    from core.app.text_safety import validate_screen, SafetyEvidenceError
    output = screen('RF010', 'My legs feel odd.')
    output['findings'][0]['missing_conditions'] = [name]
    with pytest.raises(SafetyEvidenceError, match='Unknown missing'):
        validate_screen(TextSafetyOutput.model_validate(output),
            [dict(turn_id='P1', speaker='patient', text='My legs feel odd.')], RedFlagEngine(), {'age': 40})


# 功能：呼吸描述模糊时允许引用真实血氧记录，并继续安全追问。
def test_normal_device_quote_allows_respiratory_clarification():
    from core.app.text_safety import validate_screen
    text = 'My breathing feels much worse now.'
    output = screen('RF006', text)
    finding = output['findings'][0]
    finding.update(conditions=[dict(condition_id='low_spo2', presence='absent',
        evidence=[dict(turn_id='M4', quote='oxygen_saturation: 99')])],
        evidence_status='needs_clarification', missing_conditions=['characterized_breathlessness'])
    decision = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text=text),
         dict(turn_id='M4', speaker='device', measurements={'oxygen_saturation': 99})],
        RedFlagEngine(), {'age': 34})
    assert decision['action'] == 'ask_question'


# 功能：无原话支持的阴性不能排除风险，应按未知继续询问。
def test_unsupported_absence_requires_clarification():
    from core.app.text_safety import validate_screen
    text = 'My legs feel odd.'
    output = screen('RF007', text, level='L4')
    finding = output['findings'][0]
    finding.update(presence='absent', evidence_status='not_met')
    for condition in finding['conditions']:
        condition.update(presence='absent', evidence=[])
    decision = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text=text)], RedFlagEngine(), {'age': 40})
    assert decision['action'] == 'ask_question'


# 功能：C12中RF010已充分满足时，RF007仍未知不得阻止L3升级。
def test_confirmed_l3_is_not_blocked_by_unrelated_unknown():
    from core.app.text_safety import validate_screen
    text = 'Both legs are becoming weak, the groin area is numb, and I cannot pass urine.'
    output = screen('RF010', text)
    unknown = screen('RF007', text, level='L4')['findings'][0]
    unknown.update(presence='unknown', evidence_status='needs_clarification', conditions=[],
        missing_conditions=['unilateral_weakness'])
    output['findings'].append(unknown)
    output.update(needs_clarification=True, clarification_question='Are there other symptoms?')
    result = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text=text)], RedFlagEngine(), {'age': 40})
    assert result['action'] == 'enter_alert' and result['level'] == 'L3'
    assert result['matched_rule_ids'] == ['RF010']
    assert result['evidence_review'][1]['evidence_status'] == 'needs_clarification'


# 功能：其他分支和 L4 的缺项不会挡住已满足的 L3。
def test_c07_complete_l3_branch_survives_other_missing_conditions():
    from core.app.text_safety import validate_screen
    text = 'He is difficult to wake, has not urinated today, and the rash does not fade when pressed.'
    output = screen('RF031', text)
    finding = output['findings'][0]
    finding['conditions'] = [dict(condition_id='nonblanching_rash', presence='present', evidence=finding['evidence'])]
    finding['missing_conditions'] = ['sunken_eyes', 'emergency_instability']
    result = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text=text)], RedFlagEngine(), {'age': 8})
    assert result['action'] == 'enter_alert' and result['level'] == 'L3'
    assert result['matched_rule_ids'] == ['RF031']


# 功能：整条规则只用一个证据字段时，模糊首句仍需澄清。
def test_unknown_catalog_trigger_still_requires_clarification():
    from core.app.text_safety import validate_screen
    text = 'The area around the scratch is getting redder and more painful.'
    output = screen('RF025', text)
    output['findings'][0].update(evidence_status='needs_clarification', missing_conditions=['emergency_instability'])
    result = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text=text)], RedFlagEngine(), {'age': 34})
    assert result['action'] == 'ask_question'


# 功能：无效候选不阻挡其他候选，模型建议等级只作为上限。
@pytest.mark.parametrize('rule,level', [('RF001', 'L4'), ('RF031', 'L3')])
def test_invalid_candidate_does_not_block_supported_alert(rule, level):
    from core.app.text_safety import validate_screen
    text = ('I feel chest pressure and am sweating.' if rule == 'RF001'
            else 'He is difficult to wake and is not eating.')
    output = screen(rule, text, level=level)
    invalid = screen('RF007', 'This is an AI question.', turn='A1', level='L4')['findings'][0]
    output['findings'].insert(0, invalid)
    output['suggested_level'] = 'L4'
    result = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text=text),
         dict(turn_id='A1', speaker='assistant', text='This is an AI question.')], RedFlagEngine(), {'age': 8})
    assert result['action'] == 'enter_alert' and result['level'] == level
    assert result['matched_rule_ids'] == [rule]
    assert result['source_turn_ids'] == ['P1']
    assert result['evidence_review'][0]['evidence_status'] == 'invalid_evidence'


# 功能：首次固定条件名错误时内部修正一次，不把纠错当作患者追问。
def test_condition_validation_retries_once_then_escalates(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    text = 'Everything in my right eye suddenly went black.'
    invalid = screen('RF022', text)
    invalid['findings'][0]['missing_conditions'] = ['trigger_evidence: explanation']
    service.engine, llm = screened_engine([invalid, screen('RF022', text)])
    path, first = start(client)
    result = post(client, path + '/messages', message(text, first['question_id'])).json()
    assert result['status'] == 'escalated' and result['level'] == 'L3'
    assert len(llm.screen_payloads) == 2
    assert 'validation_feedback' in llm.screen_payloads[1]
    with service.store.read() as db:
        state = service.store.load(db, first['consultation_id'])
    assert len(state['messages']) == 1
    assert [a['status'] for a in state['safety_checks'][0]['attempts']] == ['unavailable', 'completed']


# 功能：等价引号、Unicode空白和换行不改变证据内容，也不修改原始患者文本。
@pytest.mark.parametrize('actual,quote', [
    ("I've had this for five days.", 'I’ve had this for five days.'),
    ('I’m\u00a0okay\nwhen resting.', "I'm okay when resting."),
    ('He said “no pain”.', 'He said "no pain".'),
])
def test_equivalent_quote_formatting_is_accepted(actual, quote):
    from core.app.text_safety import validate_quotes, SymptomEvidence
    turns = {'P1': actual}
    validate_quotes([SymptomEvidence(turn_id='P1', quote=quote)], turns)
    assert turns['P1'] == actual


# 功能：排版兼容不能接受改写否定、症状数值、错误轮次或空引用。
@pytest.mark.parametrize('actual,quote,turn', [
    ('I can breathe normally.', 'I cannot breathe normally.', 'P1'),
    ('My temperature is 36.7.', 'My temperature is 38.7.', 'P1'),
    ('I feel tired.', 'I feel tired.', 'P9'),
    ('I feel tired.', '   ', 'P1'),
])
def test_formatting_normalization_does_not_allow_clinical_changes(actual, quote, turn):
    from core.app.text_safety import validate_quotes, SymptomEvidence, SafetyEvidenceError
    with pytest.raises(SafetyEvidenceError):
        validate_quotes([SymptomEvidence(turn_id=turn, quote=quote)], {'P1': actual})


# 功能：构造待确认呼吸规则的旧证据检查点，供增量证据回归复用。
def unresolved_breathlessness(turn='P2'):
    return {'RF006': dict(status='unknown', last_patient_turn_id=turn,
        missing_conditions=['characterized_breathlessness'],
        condition_statuses={'characterized_breathlessness': 'unknown'})}


# 功能：验证 C04 哨音原话先触发定向追问，新增持续性证据才允许升级。
def test_c04_whistling_requires_persistence_before_l3(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    whistling = 'There is a whistling sound when I breathe.'
    ongoing = 'The whistling has been continuous since this morning.'
    first = screen('RF006', whistling)
    second = screen('RF006', ongoing, turn='P2')
    for output in (first, second):
        finding = output['findings'][0]
        finding['conditions'] = [dict(condition_id='persistent_wheeze', presence='present',
                                      evidence=finding['evidence'])]
    service.engine, _ = screened_engine([first, second])
    path, opening = start(client)

    followup = post(client, path + '/messages', message(whistling, opening['question_id'])).json()

    assert followup['status'] == 'interviewing'
    assert followup['action'] == 'ask_question'
    assert followup['question'] == 'Is the whistling sound continuous, or does it come and go?'
    deliver_notifications(service)
    assert not received

    alert = post(client, path + '/messages', message(ongoing, followup['question_id'])).json()

    assert alert['status'] == 'escalated'
    assert alert['level'] == 'L3'
    assert alert['safety_origin'] == 'model_screen'
    assert alert['matched_rule_ids'] == ['RF006']


# 功能：重现本次C04旧证据被重新标充分的问题，应继续保留未知而非升级。
def test_c04_old_evidence_cannot_be_reclassified_as_confirmed():
    from core.app.text_safety import validate_screen
    old = 'I have cough and difficulty breathing.'
    transcript = [dict(turn_id='P1', speaker='patient', text=old),
        dict(turn_id='P2', speaker='patient', text='I am okay when not doing anything.'),
        dict(turn_id='P3', speaker='patient', text='Comfortable at rest.')]
    output = screen('RF006', old)
    result = validate_screen(TextSafetyOutput.model_validate(output), transcript,
        RedFlagEngine(), {'age': 34}, unresolved_breathlessness())
    assert result['action'] == 'ask_question'
    assert result['evidence_review'][0]['continuity_reason']
    assert result['evidence_review'][0]['condition_statuses']['characterized_breathlessness'] == 'unknown'


# 功能：引用重复回答或仅给发现层添加新句子，不能补齐条件层旧证据。
@pytest.mark.parametrize('repeat', [True, False])
def test_repeated_or_unrelated_new_turn_does_not_fill_condition(repeat):
    from core.app.text_safety import validate_screen
    old = 'I have trouble breathing.'
    new = old if repeat else 'I have a green cough.'
    output = screen('RF006', old, turn='P3' if repeat else 'P1')
    output['findings'][0]['evidence'] = output['findings'][0]['evidence'] + [dict(turn_id='P3', quote=new)]
    result = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text=old),
         dict(turn_id='P2', speaker='patient', text='Not sure.'),
         dict(turn_id='P3', speaker='patient', text=new)],
        RedFlagEngine(), {'age': 34}, unresolved_breathlessness())
    assert result['action'] == 'ask_question'


# 功能：真正新增的活动场景及病程证据允许升级，历史内容仍可合并使用。
def test_new_condition_evidence_allows_escalation():
    from core.app.text_safety import validate_screen
    text = 'I get short of breath when climbing stairs, starting five days ago.'
    output = screen('RF006', text, turn='P3')
    result = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text='My breathing is odd.'),
         dict(turn_id='P2', speaker='patient', text='Not sure.'),
         dict(turn_id='P3', speaker='patient', text=text)],
        RedFlagEngine(), {'age': 34}, unresolved_breathlessness())
    assert result['action'] == 'enter_alert' and result['level'] == 'L3'


# 功能：同一规则新增其他充分触发分支也能升级，不强求补齐原先那条分支。
def test_new_alternative_trigger_is_not_blocked():
    from core.app.text_safety import validate_screen
    text = 'I am coughing up blood now.'
    output = screen('RF006', text, turn='P3')
    output['findings'][0]['conditions'][0]['condition_id'] = 'hemoptysis'
    result = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text='My breathing is odd.'),
         dict(turn_id='P2', speaker='patient', text='Not sure.'),
         dict(turn_id='P3', speaker='patient', text=text)],
        RedFlagEngine(), {'age': 34}, unresolved_breathlessness())
    assert result['action'] == 'enter_alert'


# 功能：充分证据若曾因技术错误未通过，后续修复可使用检查点之后的证据，不要求患者重说。
def test_later_repair_can_use_evidence_after_last_valid_checkpoint():
    from core.app.text_safety import validate_screen
    text = 'I get short of breath when walking, starting five days ago.'
    output = screen('RF006', text, turn='P2')
    result = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text='My breathing is odd.'),
         dict(turn_id='P2', speaker='patient', text=text),
         dict(turn_id='P3', speaker='patient', text='I am still here.')],
        RedFlagEngine(), {'age': 34}, unresolved_breathlessness('P1'))
    assert result['action'] == 'enter_alert'


# 功能：HTTP多轮流程中旧引用翻案被拦截后仍继续问诊，未确认条件持续保存。
def test_http_old_evidence_flip_continues_without_alert(setup):
    client, service, received, _ = setup
    attach_context(service, baseline_context())
    old = 'I have cough and difficulty breathing.'
    first = screen('RF006', old)
    first['findings'][0].update(presence='unknown', evidence_status='needs_clarification',
        conditions=[], missing_conditions=['characterized_breathlessness'])
    second = screen('RF006', 'I am okay at rest.', turn='P2')
    second['findings'][0].update(presence='unknown', evidence_status='needs_clarification',
        conditions=[], missing_conditions=['characterized_breathlessness'])
    service.engine, _ = screened_engine([first, second, screen('RF006', old)])
    path, opening = start(client)
    response = post(client, path + '/messages', message(old, opening['question_id'])).json()
    response = post(client, path + '/messages', message('I am okay at rest.', response['question_id'])).json()
    response = post(client, path + '/messages', message('Comfortable at rest.', response['question_id'])).json()
    assert response['status'] == 'interviewing'
    deliver_notifications(service)
    assert not received
    with service.store.read() as db:
        state = service.store.load(db, opening['consultation_id'])
    assert state['unresolved_safety_concerns']['RF006']['last_patient_turn_id'] == 'P3'
    assert state['safety_checks'][-1]['evidence_review'][0]['continuity_reason']


# 功能：症状已明确但描述对象未知时，新的对象确认可以补齐发现层证据并升级。
def test_new_subject_confirmation_can_resolve_metadata():
    from core.app.text_safety import validate_screen
    old = 'Everything in the right eye went black.'
    new = 'That happened to me just now.'
    output = screen('RF022', old)
    finding = output['findings'][0]
    finding['evidence'] = finding['evidence'] + [dict(turn_id='P2', quote=new)]
    statuses = {c['condition_id']: 'present' for c in finding['conditions']}
    previous = {'RF022': dict(last_patient_turn_id='P1', missing_conditions=['subject'],
                              condition_statuses=statuses)}
    decision = validate_screen(TextSafetyOutput.model_validate(output),
        [dict(turn_id='P1', speaker='patient', text=old),
         dict(turn_id='P2', speaker='patient', text=new)], RedFlagEngine(), {'age': 34}, previous)
    assert decision['action'] == 'enter_alert'
