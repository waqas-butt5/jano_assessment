"""Deterministic dialogue engine for API tests only."""
from core.app.contract import SPEC
from core.app.engine import new_id, source_ref


class DemoEngine:
    """Exercise API branches with explicit commands without embedding clinical thresholds."""
    # 功能：返回问诊开场问题，外部问题编号由接口业务层生成。
    def first_question(self, context):
        return 'Please describe the health concern you would like to discuss today. (API demo)'

    # 功能：恢复会话、追加本轮患者回答，先检查安全规则，再调用问答流程。
    def on_message(self, state, message):
        text = message['text'].strip()
        if text == '/measure':
            return {'action': 'request_measurement', 'metrics': ['bp_systolic', 'bp_diastolic'],
                    'reason': 'API demo: please measure your blood pressure.'}
        if text == '/alert':
            return {'action': 'enter_alert', 'level': 'L4', 'reason': 'API demo alert; this is not a clinical assessment.',
                    'rule_version': 'demo-only', 'requires_immediate_action': True}
        if text == '/summary' or len(state['messages']) >= 3:
            return {'action': 'generate_summary'}
        return {'action': 'ask_question', 'question': 'Is there anything else you would like to add? (API demo)'}

    # 功能：按设备分组检查测量质量与风险，优先处理危急结果，再决定复测或继续问诊。
    def on_measurements(self, state, submission):
        # Do not mark readings as valid without applying approved quality rules.
        return {'action': 'ask_question', 'question': 'The measurements have been recorded. Is there anything else you would like to add? (API demo)'}

    # 功能：同步接口确认后的内部会话阶段，不再发起模型调用。
    def on_summary_confirmed(self, state):
        return None

    # 功能：为本机演示提供固定反馈判断，真实服务使用问诊模型。
    def interpret_summary_reply(self, state, text):
        from types import SimpleNamespace
        reply = text.strip().lower().rstrip('.!')
        if reply in {"yes, that's correct", "i confirm the summary"}:
            return SimpleNamespace(decision='confirm')
        if reply in {'i want to change something', 'i am not sure'}:
            return SimpleNamespace(decision='clarify')
        return SimpleNamespace(decision='request_changes')

    # 功能：根据完整会话及患者修改生成总结，转换协议字段并保留降级和未解决信息。
    def summary(self, state):
        subjective = {key: [] for key in SPEC['components']['schemas']['Subjective']['properties']}
        facts = []
        for message in state['messages']:
            if message['text'].startswith('/'):
                continue
            fact_id = new_id()
            facts.append(dict(fact_id=fact_id, field_path='subjective.history_of_present_illness',
                              value=message['text'], status='reported', supersedes_fact_id=None,
                              source_refs=[source_ref('patient_message', message['message_id'], message['occurred_at'])]))
            subjective['history_of_present_illness'].append({'text': message['text'], 'fact_ids': [fact_id]})
        # The demo appends corrections; the real engine must interpret them and link replacement facts.
        for correction in state['corrections']:
            fact_id = new_id()
            text = 'Patient correction (pending manual review): ' + correction['corrections_context']
            facts.append(dict(fact_id=fact_id, field_path='subjective.history_of_present_illness', value=text,
                              status='reported', supersedes_fact_id=None,
                              source_refs=[source_ref('patient_correction', correction['confirmation_id'], correction['confirmed_at'])]))
            subjective['history_of_present_illness'].append({'text': text, 'fact_ids': [fact_id]})
        content = dict(subjective=subjective, objective=state['measurements'], safety_handoff=state['safety'],
                       outstanding_questions=['The demo engine does not assess clinical completeness or measurement quality.'], facts=facts,
                       question_answer_audit=state['audit'] if state['context']['consent_recording'] else [])
        text = '\n'.join(item['text'] for item in subjective['history_of_present_illness']) or 'No patient-reported information is available.'
        return content, text
