"""A/B local text matching without disabling model or numerical safety checks."""
from core.interview.config import Settings,load_settings_from_env
from core.interview.clinical_safety import RedFlagEngine,SafetyAction
from core.app.interview_engine import InterviewEngine
from test_api import setup,start,post,message,reading
from test_interview_engine import ScriptedLLM,ASK
from test_text_safety import screen,screened_engine
from test_initial_context_measurements import baseline_context,attach_context


# 功能：默认保持本地规则开启，显式关闭只影响文本拦截而非规则目录。
def test_local_text_switch_defaults_on():
    text='My tongue is swelling and breathing is difficult.'
    assert RedFlagEngine().assess_message(text,{'age':30}).action==SafetyAction.ESCALATE
    off=RedFlagEngine(enabled=False)
    assert off.assess_message(text,{'age':30}).action==SafetyAction.ACCEPT
    assert off.rules['system_rules']


# 功能：进程开关覆盖profile里的相反值，启动参数通过环境传入后不会被模型配置覆盖。
def test_process_switch_overrides_profile(monkeypatch,tmp_path):
    p=tmp_path/'model.env';p.write_text('LLM_MODEL=test\nENABLE_LOCAL_TEXT_RULES=true\n')
    monkeypatch.setenv('ENABLE_LOCAL_TEXT_RULES','false')
    assert load_settings_from_env(p).enable_local_text_rules is False


# 功能：关闭时HTTP和复用引擎内部的所有本地文本检查都保持关闭。
def test_all_http_local_matchers_share_switch():
    engine=InterviewEngine(ScriptedLLM([ASK]),Settings(_env_file=None,enable_local_text_rules=False))
    assert not engine.red_flags.enabled
    assert not engine.model.red_flag_engine.enabled
    assert not engine.workflow.red_flag_safety.enabled


# 功能：关闭本地规则后仍由结构化模型识别同一危险句并发出警报，记录模式供对照。
def test_model_screen_stays_active_when_local_rules_are_off(setup):
    client,service,_,_=setup;attach_context(service,baseline_context())
    text='My tongue is swelling and breathing is difficult.'
    engine,llm=screened_engine([screen('RF014',text,level='L4')])
    for matcher in [engine.red_flags,engine.model.red_flag_engine,engine.workflow.red_flag_safety]:matcher.enabled=False
    service.engine=engine;path,first=start(client)
    response=post(client,path+'/messages',message(text,first['question_id'])).json()
    assert response['level']=='L4' and response['safety_origin']=='model_screen'
    assert len(llm.screen_payloads)==1
    with service.store.read() as db:state=service.store.load(db,first['consultation_id'])
    assert state['safety_policy']==dict(local_text_rules_enabled=False,model_text_screen_enabled=True,numeric_measurement_rules_enabled=True)


# 功能：关闭本地文本规则时，首次危急数值仍不依赖模型即可升级。
def test_numeric_measurements_stay_active_with_local_text_off(setup):
    client,service,_,_=setup;context=baseline_context()
    next(r for r in context['initial_measurements']['measurements'] if r['metric']=='spo2')['value']=92
    attach_context(service,context)
    service.engine=InterviewEngine(ScriptedLLM([]),Settings(_env_file=None,enable_local_text_rules=False))
    _,response=start(client)
    assert response['level']=='L3' and response['safety_origin']=='measurement_rule'


# 功能：模型不可用时，关闭模式不能从复用引擎偷偷恢复本地拦截。
def test_disabled_local_rules_do_not_reappear_after_model_failure(setup):
    client,service,received,_=setup;attach_context(service,baseline_context())
    engine,_=screened_engine([TimeoutError(),TimeoutError()])
    for matcher in [engine.red_flags,engine.model.red_flag_engine,engine.workflow.red_flag_safety]:matcher.enabled=False
    service.engine=engine;path,first=start(client)
    result=post(client,path+'/messages',message('My tongue is swelling and breathing is difficult.',first['question_id'])).json()
    assert result['action']=='ask_question' and result['status']=='interviewing'
    with service.store.read() as db:state=service.store.load(db,first['consultation_id'])
    assert state['unavailable_safety_checks']
    assert not received
