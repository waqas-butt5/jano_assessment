"""Regression coverage for local negation scope and repeated positive mentions."""
import pytest

from core.interview.clinical_safety import RedFlagEngine, SafetyAction

LONG_DENIAL = (
    'What I can tell you is: Gradual intermittent right earache developed one day '
    'prior to consultation; No reported ear discharge, hearing change, swelling '
    'or redness behind ear, severe headache, vomiting, neck stiffness, dizziness '
    'or difficulty breathing.'
)


# 功能：长串否定症状不能因超过字符窗口而被当作儿童呼吸急症。
@pytest.mark.parametrize('text', [
    LONG_DENIAL,
    LONG_DENIAL.replace('No reported', 'Mother denies'),
    LONG_DENIAL.replace('No reported', 'Without'),
    'He has no difficulty breathing or blue lips.',
])
def test_long_denied_symptom_list_does_not_alert(text):
    result = RedFlagEngine().assess_message(text, {'age': 5})
    assert result.action == SafetyAction.ACCEPT


# 功能：否定后明确转折、换句或新主谓句中的阳性症状仍触发儿童急症。
@pytest.mark.parametrize('ending', [
    ' But now he has difficulty breathing.',
    ' However, he has difficulty breathing.',
    ' Yet he has difficulty breathing.',
    ' He has difficulty breathing.',
    ' And he has difficulty breathing.',
    ' He’s having difficulty breathing.',
])
def test_denial_cannot_hide_later_positive_breathing(ending):
    result = RedFlagEngine().assess_message(LONG_DENIAL + ending, {'age': 5})
    assert result.action == SafetyAction.ESCALATE
    assert any(f.code == 'UF007' for f in result.findings)


# 功能：无句号的新主谓句应终止前面的否定列举作用域。
def test_new_subject_ends_negation_without_sentence_break():
    text = 'No fever or vomiting, and he has difficulty breathing.'
    result = RedFlagEngine().assess_message(text, {'age': 5})
    assert any(f.code == 'UF007' for f in result.findings)


# 功能：无尿是阳性症状，不能将随后的难以唤醒错误否定。
def test_not_urinated_does_not_negate_following_danger():
    text = 'He has not urinated and is difficult to wake, and his rash does not fade when I press.'
    result = RedFlagEngine().assess_message(text, {'age': 5})
    assert result.action == SafetyAction.ESCALATE


# 功能：复现C10和C11的嵌套/委婉否定，不能当成肯定危险症状直接升级。
@pytest.mark.parametrize('text', [
    "No, I'm not breathless, and I can speak normally. I don't think I'm turning blue or gray.",
    "It didn't come on suddenly. I wouldn't say it's the worst headache I've ever had. And no, I haven't had weakness or confusion.",
    'I do not think I am turning blue.',
    'I don’t really believe he is turning blue.',
    'I would not say it is the worst headache.',
])
def test_nested_and_hedged_denial_does_not_alert(text):
    assert RedFlagEngine().assess_message(text,{'age':30}).action==SafetyAction.ACCEPT


# 功能：外层否定不能掩盖后续明确转折或独立分句中的阳性，且同一词组可再次触发。
@pytest.mark.parametrize('text', [
    "I don't think I'm turning blue, but now my lips are turning blue.",
    "I wouldn't say it was the worst headache yesterday. Now this is the worst headache of my life.",
    "I don't think I'm turning blue, and I am struggling to breathe.",
    "I don't think I'm turning blue, I'm struggling to breathe.",
    'I am turning blue and cannot speak full sentences.',
])
def test_negative_cognition_does_not_hide_independent_positive(text):
    assert RedFlagEngine().assess_message(text,{'age':30}).action==SafetyAction.ESCALATE
