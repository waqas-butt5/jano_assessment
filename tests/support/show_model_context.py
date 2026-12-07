"""Build the actual decision payload using synthetic records and a fake model."""
import json
from pathlib import Path

from core.app.engine import new_id
from core.app.interview_engine import InterviewEngine
from core.app.service import ConsultationService, now
from core.interview.baseline_interview import BaselineModelDecision
from core.interview.config import Settings
from demo.mock_backend import context
from tests.support.context import complete_context


class ExampleBackend:
    # 功能：构造已授权的合成病史和用药记录，不读取真实后台患者资料。
    def context(self, consultation_id):
        data = complete_context(context(consultation_id))
        data['patient']['patient_id'] = '11111111-1111-4111-8111-111111111111'
        data['todays_visit']['visit_type'] = 'first'
        data['availability'].update(conditions='available', medications='available')
        data['conditions'] = [dict(condition_id='22222222-2222-4222-8222-222222222222',
                                   name='Type 2 diabetes', status='chronic', version=1)]
        data['medications'] = [dict(medication_id='33333333-3333-4333-8333-333333333333',
                                    name='Metformin', dose='500 mg', frequency='twice daily',
                                    status='active', version=1)]
        return data


class CaptureModel:
    # 功能：截获真实组装的模型输入，并返回固定提问，完全不请求外部模型。
    def generate_structured(self, *, system_prompt, user_prompt, response_model):
        from core.app.text_safety import TextSafetyOutput
        if response_model is TextSafetyOutput:
            return TextSafetyOutput(findings=[], suggested_level=None, needs_clarification=False, clarification_question=None)
        payload = json.loads(user_prompt)
        if payload.get('task') == 'phrase_one_required_information_goal':
            return BaselineModelDecision(action='ask', next_target_id=payload['target']['target_id'],
                                         next_question='When did the cough start?')
        self.payload = payload
        return BaselineModelDecision(action='ask', acknowledgement='Thank you.', next_question='When did the cough start?')


# 功能：通过真实接口适配和原问答流程生成可重复查看的合成模型上下文。
def build_example():
    model = CaptureModel()
    engine = InterviewEngine(model, Settings(_env_file=None))
    service = ConsultationService(None, ExampleBackend(), engine)
    state, first = service.start({'consultation_id': '44444444-4444-4444-8444-444444444444'})
    body = dict(message_id=new_id(), reply_to_question_id=first['question_id'],
                text='I have had a cough for three days.', occurred_at=now())
    service.message(state, body, [])
    return model.payload


# 功能：将纯合成的模型输入样例写入测试示例目录，便于查看而不启用敏感日志。
def main():
    path = Path(__file__).with_name('model_context.example.json')
    path.write_text(json.dumps(build_example(), ensure_ascii=False, indent=2) + '\n')
    print('Synthetic model context written to: ' + str(path))


if __name__ == '__main__':
    main()
