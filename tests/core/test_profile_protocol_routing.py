import json

import pytest

from core.interview.complaint_protocol_retriever import retrieve_relevant_protocols
from core.interview.llm import load_prompt
from core.interview.baseline_interview import BaselineSession
from test_interview_engine import engine, ASK


def protocols(context, disclosure="I'm here for a wellness check-up.", maximum=2):
    return retrieve_relevant_protocols(load_prompt('common_complaint_attention.txt'),
        patient_text=disclosure, context_text=json.dumps(context), patient_context=context, max_protocols=maximum)


def test_known_pregnancy_adds_maternal_path_without_reasking_patient():
    result = protocols({'pregnancy_status': 'pregnant'})
    assert [p['protocol_id'] for p in result] == ['common_07', 'common_16']
    assert result[-1]['matched_patient_context'] is True
    assert result[-1]['matched_current_disclosure'] is False


def test_nested_backend_profile_is_also_supported():
    assert 'common_16' in [p['protocol_id'] for p in protocols({'patient': {'pregnancy_status': 'pregnant'}})]


@pytest.mark.parametrize('status', ['not_pregnant', 'not_applicable', 'prefer_not_to_say', None])
def test_other_pregnancy_statuses_do_not_add_maternal_path(status):
    result = protocols({'pregnancy_status': status, 'old_record': 'previously pregnant, prenatal care'})
    assert [p['protocol_id'] for p in result] == ['common_07']


def test_pregnancy_does_not_replace_the_acute_complaint_with_a_wellness_interview():
    result = protocols({'pregnancy_status': 'pregnant'}, 'I have cough and difficulty breathing.')
    assert result[0]['protocol_id'] == 'common_02'
    assert 'common_16' not in [p['protocol_id'] for p in result]


def test_pregnant_wellness_respects_single_protocol_limit():
    assert [p['protocol_id'] for p in protocols({'pregnancy_status': 'pregnant'}, maximum=1)] == ['common_16']


def test_zero_limit_still_returns_no_protocols():
    assert protocols({'pregnancy_status': 'pregnant'}, maximum=0) == []


@pytest.mark.parametrize('volunteered_in_setup', [False, True])
def test_decision_payload_uses_profile_and_clinical_concern_not_setup_reply(volunteered_in_setup):
    interview, llm = engine([ASK])
    context = {'pregnancy_status': 'pregnant'}
    turns = [{'turn_id': 'B1', 'speaker': 'patient', 'text': "Those readings aren't available."}]
    if volunteered_in_setup:
        context['pre_intake_chief_concern'] = "I'm here for a wellness check-up."
    else:
        turns.append({'turn_id': 'P1', 'speaker': 'patient', 'text': "I'm here for a wellness check-up."})
    session = BaselineSession(patient_context=context, transcript=turns, patient_turn_count=1)
    interview.model.decide(session)
    payload = llm.calls[0][1]
    assert payload['patient_context']['pregnancy_status'] == 'pregnant'
    assert [p['protocol_id'] for p in payload['relevant_complaint_attention']] == ['common_07', 'common_16']
    assert session.active_complaint_protocol_ids == ['common_07', 'common_16']
