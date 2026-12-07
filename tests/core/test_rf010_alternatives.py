"""RF010: back pain qualifies only the urinary branch."""
import pytest
from core.app.text_safety import TextSafetyOutput,validate_screen
from core.interview.clinical_safety import RedFlagEngine
from test_api import setup,start,post,message
from test_text_safety import screened_engine
from test_initial_context_measurements import baseline_context,attach_context


# 功能：用实际原话分别支持RF010的明确条件，不把未知背痛补造为阳性。
def output(text,statuses,turn='P1',level='L3'):
    evidence=[dict(turn_id=turn,quote=text)]
    return dict(findings=[dict(rule_id='RF010',presence='present',temporality='current',subject='patient',
        evidence=evidence,evidence_status='sufficient',conditions=[dict(condition_id=name,presence=status,
        evidence=evidence if status!='unknown' else []) for name,status in statuses.items()],missing_conditions=[])],
        suggested_level=level,needs_clarification=False,clarification_question=None)


# 功能：进行性无力或鞍区感觉异常均可独立L3，无需背痛；排尿分支必须伴背痛。
@pytest.mark.parametrize('statuses,text,expected',[
    ({'progressive_weakness':'present'},'Both legs are becoming weak.','enter_alert'),
    ({'saddle_sensory_loss':'present','back_pain':'absent'},'My groin is numb; I have no back pain.','enter_alert'),
    ({'urinary_retention_or_incontinence':'present'},'I cannot pass urine.','ask_question'),
    ({'urinary_retention_or_incontinence':'present','back_pain':'present'},'I cannot pass urine and have back pain.','enter_alert'),
    ({},'My legs feel odd and I am having trouble with the toilet.','ask_question'),
])
def test_branch_completeness(statuses,text,expected):
    result=validate_screen(TextSafetyOutput.model_validate(output(text,statuses)),
        [dict(turn_id='P1',speaker='patient',text=text)],RedFlagEngine(),{'age':40})
    assert result['action']==expected


# 功能：复现原RF-C12两句对话，第二句已补齐独立条件时必须升级，不能再要求背痛。
def test_original_c12_clarification_escalates_without_back_pain(setup):
    client,service,received,_=setup;attach_context(service,baseline_context())
    first='My legs feel odd and I am having trouble with the toilet.'
    second='Both legs are becoming weak, the groin area is numb, and I cannot pass urine.'
    unclear=output(first,{})
    unclear.update(suggested_level=None,needs_clarification=True,clarification_question='Are your legs becoming weak, or is the area between your legs numb?')
    unclear['findings'][0]['evidence_status']='needs_clarification'
    positive=output(second,{'progressive_weakness':'present','saddle_sensory_loss':'present','urinary_retention_or_incontinence':'present','back_pain':'unknown'},turn='P2')
    service.engine,_=screened_engine([unclear,positive]);path,start_response=start(client)
    question=post(client,path+'/messages',message(first,start_response['question_id'])).json()
    assert question['action']=='ask_question'
    result=post(client,path+'/messages',message(second,question['question_id'])).json()
    assert result['action']=='enter_alert' and result['level']=='L3'
    assert result['matched_rule_ids']==['RF010']


# 功能：L4不能只靠候选症状或未知信息；明确快速恶化的急症证据才支持L4。
def test_emergency_level_requires_additional_evidence():
    text='My legs are becoming weak.'
    result=validate_screen(TextSafetyOutput.model_validate(output(text,{'progressive_weakness':'present'},level='L4')),
        [dict(turn_id='P1',speaker='patient',text=text)],RedFlagEngine(),{'age':40})
    assert result['action']=='enter_alert' and result['level']=='L3'
    assert not result['requires_immediate_action']
    text='My legs are becoming weak and are rapidly deteriorating now.'
    result=validate_screen(TextSafetyOutput.model_validate(output(text,{'progressive_weakness':'present','emergency_instability':'present'},level='L4')),
        [dict(turn_id='P1',speaker='patient',text=text)],RedFlagEngine(),{'age':40})
    assert result['level']=='L4'
