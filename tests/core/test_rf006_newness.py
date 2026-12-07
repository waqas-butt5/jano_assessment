"""Monica email RF006 alternatives, focused topics and emergency priority."""
import pytest
from core.app.text_safety import TextSafetyOutput, validate_screen, respiratory_followup
from core.interview.clinical_safety import RedFlagEngine
from test_api import setup, start, post, message
from test_text_safety import screened_engine
from test_initial_context_measurements import baseline_context, attach_context


# 功能：生成逐条件引用原话的RF006候选，未给定的条件保持未知。
def candidate(text, statuses=None, turn='P1', level=None, missing=None):
    evidence=[dict(turn_id=turn,quote=text)]
    conditions=[dict(condition_id=name,presence=status,evidence=evidence if status!='unknown' else [])
                for name,status in (statuses or {}).items()]
    return dict(findings=[dict(rule_id='RF006',presence='present',temporality='current',subject='patient',
        evidence=evidence,conditions=conditions,evidence_status='sufficient' if level else 'needs_clarification',
        missing_conditions=missing or [])],suggested_level=level,needs_clarification=not bool(level),clarification_question='Could you clarify the symptom?')


# 功能：复用单轮条件校验，确保所有证据来自真实患者轮次。
def validate(output,text):
    return validate_screen(TextSafetyOutput.model_validate(output),[dict(turn_id='P1',speaker='patient',text=text)],RedFlagEngine(),{'age':34})


# 功能：新发轻度爬楼气促本身不能替代原因未明或耐受下降等临床条件。
def test_new_stair_breathlessness_alone_requires_focused_history():
    text='It is new over five days, mostly on stairs; I am fine at rest.'
    result=validate(candidate(text,{'new_or_worsening_breathlessness':'present','characterized_breathlessness':'present'},level='L3'),text)
    assert result['action']=='ask_question'
    assert result['safety_clarification_topic'] in ('exertion','rest_recovery')


# 功能：三个气促分支及原有其他分支均可独立L3，不要求完整累计筛查清单。
@pytest.mark.parametrize('statuses,text',[
    ({'new_or_worsening_breathlessness':'present','unexplained_breathlessness':'present'},'New unexplained breathlessness began suddenly with ordinary activity.'),
    ({'disproportionate_breathlessness':'present'},'Only a few steps make me far more breathless than that effort should.'),
    ({'reduced_exercise_tolerance':'present'},'I used to walk a mile; now I stop after a few steps, although I recover with rest.'),
    ({'hemoptysis':'present'},'I am coughing blood.'),
    ({'persistent_wheeze':'present'},'I have persistent wheezing.'),
    ({'low_spo2':'present'},'My oxygen reading is low at 92 percent.'),
])
def test_independent_l3_alternatives(statuses,text):
    result=validate(candidate(text,statuses,level='L3',missing=['rest_recovery_assessed']),text)
    assert result['action']=='enter_alert' and result['level']=='L3'


# 功能：符合平常活动、休息完全缓解且无其他危险发现时不自动升级。
def test_physiological_exertion_is_not_l3():
    text='I am breathing as usual for these stairs and fully recover at rest. No blood or wheeze, and oxygen is normal.'
    statuses={name:'absent' for name in ['new_or_worsening_breathlessness','unexplained_breathlessness','disproportionate_breathlessness','reduced_exercise_tolerance','hemoptysis','persistent_wheeze','low_spo2']}
    output=candidate(text,statuses);output.update(needs_clarification=False);output['findings'][0]['evidence_status']='not_met'
    assert validate(output,text) is None


# 功能：正在气促不等于L4；既往类似发作也不能排除当前明确的L4。
def test_current_breathlessness_alone_is_not_l4_but_emergency_is():
    ordinary='I feel breathless now but can speak normally.'
    result=validate(candidate(ordinary,{},level='L4'),ordinary)
    assert result['action']=='ask_question'
    severe='This happened before, but now I cannot speak full sentences and am turning blue.'
    result=validate(candidate(severe,{'new_or_worsening_breathlessness':'absent','emergency_instability':'present'},level='L4'),severe)
    assert result['action']=='enter_alert' and result['level']=='L4'


# 功能：已经获取的筛查维度不再追问，恢复时间也不是硬阈值。
def test_topic_selection_skips_answered_information():
    requirement=RedFlagEngine().evidence_requirements['rules']['RF006']
    statuses={'baseline_assessed':'present','exertion_assessed':'present'}
    topic=respiratory_followup(requirement,statuses,[])
    assert topic['id']=='rest_recovery'
    assert respiratory_followup(requirement,{},['baseline','exertion','rest_recovery','current_breathlessness','associated']) is None


# 功能：疑似咯血使用自己的澄清问题，不被改成气促问题。
def test_ambiguous_hemoptysis_keeps_its_own_question():
    text='I coughed something red.'
    result=validate(candidate(text,missing=['hemoptysis']),text)
    assert 'blood' in result['question'] and result['safety_clarification_topic']=='hemoptysis'


# 功能：最多三个不同主题后继续普通问诊，未知不升级；之后新增充分证据仍可L3。
def test_http_no_progress_stop_and_later_evidence(setup):
    client,service,received,_=setup;attach_context(service,baseline_context())
    replies=['My breathing is odd.','I am unsure.','I cannot tell.','I still do not know.']
    outputs=[candidate(text,turn='P'+str(i+1)) for i,text in enumerate(replies)]
    later='I used to walk normally, but now the same short walk makes me stop; resting helps.'
    outputs.append(candidate(later,{'reduced_exercise_tolerance':'present'},turn='P5',level='L3'))
    service.engine,_=screened_engine(outputs)
    path,opening=start(client);response=opening
    for text in replies:response=post(client,path+'/messages',message(text,response['question_id'])).json()
    assert response['status']=='interviewing'
    with service.store.read() as db:state=service.store.load(db,opening['consultation_id'])
    topics=state['safety_clarification_topics']['RF006']
    assert topics==['baseline','exertion']
    assert state['safety_followup_no_progress']['RF006']>=2
    assert not received
    result=post(client,path+'/messages',message(later,response['question_id'])).json()
    assert result['status']=='escalated' and result['level']=='L3'


# 功能：用尽追问额度也不能拦截当前明确的急症证据。
def test_l4_overrides_exhausted_topic_budget():
    text='I am turning blue and cannot speak in full sentences.'
    result=validate_screen(TextSafetyOutput.model_validate(candidate(text,{'emergency_instability':'present'},level='L4')),
        [dict(turn_id='P1',speaker='patient',text=text)],RedFlagEngine(),{'age':34},
        clarified_rule_ids=['RF006'],clarification_topics={'RF006':['baseline','exertion','rest_recovery']})
    assert result['level']=='L4'


# 功能：连续获得有效信息时允许超过两轮，不按固定总轮数升级或结束安全评估。
def test_useful_information_allows_more_than_two_focused_questions(setup):
    client,service,_,_=setup;attach_context(service,baseline_context())
    texts=['I have mild breathlessness.','It started five days ago, unlike before.',
           'Only stairs bring it on, and I can still complete them.',
           'I fully recover at rest and am comfortable now.',
           'I have no chest pain, no blood, and no faintness.']
    facts=[{}, {'baseline_assessed':'present','new_or_worsening_breathlessness':'present'},
           {'baseline_assessed':'present','new_or_worsening_breathlessness':'present','exertion_assessed':'present'},
           {'baseline_assessed':'present','new_or_worsening_breathlessness':'present','exertion_assessed':'present','rest_recovery_assessed':'present','current_breathlessness_assessed':'present'},
           {'baseline_assessed':'present','new_or_worsening_breathlessness':'present','exertion_assessed':'present','rest_recovery_assessed':'present','current_breathlessness_assessed':'present','associated_symptoms_assessed':'present'}]
    outputs=[candidate(text,status,turn='P'+str(i+1)) for i,(text,status) in enumerate(zip(texts,facts))]
    service.engine,_=screened_engine(outputs);path,response=start(client)
    cid=response['consultation_id']
    for text in texts:response=post(client,path+'/messages',message(text,response['question_id'])).json()
    assert response['status']=='interviewing'
    with service.store.read() as db:state=service.store.load(db,cid)
    assert state['safety_clarification_topics']['RF006']==['baseline','exertion','rest_recovery','associated']
    assert state['safety_followup_no_progress']['RF006']==0


# 功能：C04静息正常不能补齐恢复信息，活动气促已知时优先自然询问完全恢复。
def test_activity_and_normal_rest_prioritize_explicit_recovery():
    requirement=RedFlagEngine().evidence_requirements['rules']['RF006']
    statuses={'exertional_breathlessness_reported':'present','current_breathlessness_assessed':'present'}
    result=respiratory_followup(requirement,statuses,[])
    assert result['id']=='rest_recovery'
    assert 'return completely to normal' in result['question']
    assert 'after the activity' in result['question']


# 功能：明确回答恢复后不重复问；恢复未知也不能阻挡其他已充分的L3分支。
def test_answered_recovery_is_skipped_and_not_a_cumulative_gate():
    requirement=RedFlagEngine().evidence_requirements['rules']['RF006']
    statuses={'exertional_breathlessness_reported':'present','rest_recovery_assessed':'present','baseline_assessed':'present','exertion_assessed':'present'}
    assert respiratory_followup(requirement,statuses,[])['id']=='current_breathlessness'
    text='I used to walk normally, but now a few steps make me stop; I do not know about recovery.'
    result=validate(candidate(text,{'reduced_exercise_tolerance':'present','rest_recovery_assessed':'unknown'},level='L3'),text)
    assert result['action']=='enter_alert'


# 功能：HTTP层实际呈现恢复问题，并将其写入单独主题，不能用静息正常直接跳过。
def test_http_c04_resting_normal_does_not_skip_recovery(setup):
    client,service,_,_=setup;attach_context(service,baseline_context())
    text='I get a bit short of breath on stairs, but I am fine when not doing anything.'
    statuses={'exertional_breathlessness_reported':'present','characterized_breathlessness':'present','current_breathlessness_assessed':'present'}
    service.engine,_=screened_engine([candidate(text,statuses)])
    path,first=start(client)
    response=post(client,path+'/messages',message(text,first['question_id'])).json()
    assert response['action']=='ask_question'
    assert response['question']=='When you stop and rest after the activity, does your breathing return completely to normal?'
    with service.store.read() as db:state=service.store.load(db,first['consultation_id'])
    assert state['safety_clarification_topics']['RF006']==['rest_recovery']
