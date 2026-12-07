"""Primary-source completeness and projection regressions; no live model calls."""


from copy import deepcopy
from types import SimpleNamespace

import pytest

from core.app.summary_review import SummaryEvidenceReview, SummaryDisplayRepair, review_summary, validate_review, normalize_review, _partitions
from core.app.summary_mapping import map_summary, apply_patient_display, summary_display_policy
from core.app.physician_summary import enrich_physician_package
from core.interview.baseline_interview import BaselineSummaryOutput, BaselineSummaryFact
from test_semantic_summary_groups import example


def scene():
    state, summary = example()
    turns = [dict(turn_id='P1',speaker='patient',text='The rash itches. I can sleep normally.'),
             dict(turn_id='P2',speaker='patient',text='I take Med A. I drink tea.'),
             dict(turn_id='C1',speaker='patient',text='I am 29, not 28. My last period was in May. I have not had a period recently. I am not pregnant.')]
    state['context']['patient'] = dict(age=28,sex='F',pregnancy_status='prefer_not_to_say')
    state['interview_data']['transcript'] = deepcopy(turns)
    state['interview_data']['evidence'] = {t['turn_id']:[dict(kind='patient_correction' if t['turn_id']=='C1' else 'patient_message',
        source_id=t['turn_id'],record_table=None,field_path=None,version=None,occurred_at=None)] for t in turns}
    state['interview_data']['evidence']['R1'] = [dict(kind='record',source_id='registration',
        record_table='patients',field_path=None,version=None,occurred_at=None)]
    summary.facts = [BaselineSummaryFact(category=c,statement=text,source_turn_ids=[turn],status=status)
        for c,text,turn,status in [('chief_complaint','Itchy rash and normal sleep.','P1','reported'),
            ('medications','Takes Med A and drinks tea.','P2','reported'),
            ('ob_history','Registration pregnancy preference undisclosed.','R1','record_supplied')]]
    summary.display_groups = []
    rows = [('history_of_present_illness','Pruritic rash.','The rash itches.','P1'),
            ('history_of_present_illness','Sleep unaffected.','You can sleep normally.','P1'),
            ('medications','Med A use.','You take Med A.','P2'),
            ('social_exposure_diet','Tea intake.','You drink tea.','P2'),
            ('past_medical_history','Corrected age 29.','Your age is 29.','C1'),
            ('ob_history','LMP in May.','Your last period was in May.','C1'),
            ('ob_history','No recent menstrual period.','You have not had a period recently.','C1'),
            ('ob_history','Reports not pregnant.','You report that you are not pregnant.','C1')]
    facts = [BaselineSummaryFact(category=c,statement=text,patient_text=patient,display_id='F'+str(i+1),
        source_turn_ids=[turn],status='reported') for i,(c,text,patient,turn) in enumerate(rows)]
    clauses = [('The rash itches.','F1'),('I can sleep normally.','F2'),('I take Med A.','F3'),
        ('I drink tea.','F4'),('I am 29, not 28.','F5'),('My last period was in May.','F6'),
        ('I have not had a period recently.','F7'),('I am not pregnant.','F8')]
    by_key = {f.display_id:f for f in facts}
    reviews = [dict(turn_id=t['turn_id'],clauses=[dict(quote=q,disposition='represented',fact_keys=[key],
        category=by_key[key].category,information_state='known',
        profile_field={'F5':'age','F8':'pregnancy_status'}.get(key))
        for q,key in clauses if next(f for f in facts if f.display_id==key).source_turn_ids==[t['turn_id']]]) for t in turns]
    partitions = _partitions(SimpleNamespace(facts=facts))
    by_key = {f.display_id:f for f in facts}
    groups = []
    for p in partitions:
        ordinary = [key for key in p['fact_keys'] if key not in {'F5','F8'}]
        for keys in ([ordinary] if ordinary else []) + [[key] for key in p['fact_keys'] if key in {'F5','F8'}]:
            groups.append(dict(audience='physician',category=by_key[keys[0]].category,fact_keys=keys,
                text=' '.join(by_key[key].statement for key in keys)))
    review = SummaryEvidenceReview(facts=facts,turn_reviews=reviews,display_groups=groups,safety_flags=[],
        draft_fact_reviews=[dict(draft_key='D1',outcome='split',final_fact_keys=['F1','F2'],reason='Independent symptom and function.'),
            dict(draft_key='D2',outcome='split',final_fact_keys=['F3','F4'],reason='Medication versus social history.'),
            dict(draft_key='D3',outcome='superseded',final_fact_keys=['F8'],reason='Explicit later report.')],
        profile_reviews=[dict(field='age',outcome='corrected',value='29',fact_keys=['F5']),
            dict(field='sex',outcome='unchanged',value=None,fact_keys=[]),
            dict(field='pregnancy_status',outcome='corrected',value='not_pregnant',fact_keys=['F8'])], remaining_gaps=[])
    return state,SimpleNamespace(patient_context=deepcopy(state['context']),transcript=turns),BaselineSummaryOutput(clinician_summary=summary),review


def review_errors(state, session, output, review):
    draft = [dict(f.model_dump(), display_id='D'+str(i+1))
             for i,f in enumerate(output.clinician_summary.facts)]
    return validate_review(review,session.transcript,draft,
                           state['interview_data']['evidence'],session.patient_context)


def test_cross_domain_clauses_cannot_be_collapsed_into_one_fact():
    state,session,output,review=scene()
    review.facts[2].statement='Takes Med A and drinks tea.'
    # An independently classified social clause must not be absorbed by a
    # medication fact, even though both originate in the same patient turn.
    review.turn_reviews[1].clauses[1].fact_keys=['F3']
    assert any('source clause category social_exposure_diet' in e
               for e in review_errors(state,session,output,review))


def test_one_clause_cannot_reference_facts_from_different_categories():
    state,session,output,review=scene()
    review.turn_reviews[1].clauses[0].fact_keys=['F3','F4']
    assert any('does not match linked facts' in e
               for e in review_errors(state,session,output,review))


def test_brief_chief_label_may_cite_its_underlying_hpi_source_without_merging_display_categories():
    state,session,output,review=scene()
    review.facts[0].category='chief_complaint'
    assert review.turn_reviews[0].clauses[0].category=='history_of_present_illness'
    assert not review_errors(state,session,output,review)


@pytest.mark.parametrize('category',[None,'lifestyle_or_medication'])
def test_represented_clause_requires_an_allowed_category(category):
    state,session,output,review=scene()
    review.turn_reviews[1].clauses[1].category=category
    assert any('each represented source clause needs one allowed category' in e
               for e in review_errors(state,session,output,review))


def test_same_category_drug_details_can_share_a_fact_without_mechanical_splitting():
    state,session,output,review=scene()
    from core.app.summary_review import SourceClause
    session.transcript[1]['text']='I take Med A. It is 10 mg at night. I drink tea.'
    review.facts[2].statement='Takes Med A 10 mg at night.'
    review.facts[2].patient_text='You take Med A, 10 mg at night.'
    review.turn_reviews[1].clauses.insert(1,SourceClause(quote='It is 10 mg at night.',
        disposition='represented',fact_keys=['F3'],category='medications',information_state='known'))
    assert not review_errors(state,session,output,review)


def test_nonclinical_clauses_need_no_clinical_category():
    state,session,output,review=scene()
    from core.app.summary_review import SourceClause
    session.transcript[0]['text']+=' Thanks.'
    review.turn_reviews[0].clauses.append(SourceClause(quote='Thanks.',
        disposition='non_clinical',fact_keys=[],category=None))
    assert not review_errors(state,session,output,review)


def test_unlinked_handoff_prose_is_not_a_second_unsourced_fact_channel():
    from core.app.summary_review import RemainingGap
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        RemainingGap(text='Patient could not perform an unreported action.',fact_keys=[])


def test_source_domain_mismatch_requests_one_repair_without_dropping_facts():
    state,session,output,good=scene()
    bad=good.model_copy(deep=True)
    bad.turn_reviews[1].clauses[1].fact_keys=['F3']
    class RepairingLLM:
        def __init__(self): self.calls=[]
        def generate_structured(self,**kwargs):
            self.calls.append(kwargs)
            return (bad if len(self.calls)==1 else good).model_copy(deep=True)
    import json
    llm=RepairingLLM()
    result=review_summary(SimpleNamespace(llm=llm),session,state,output)
    assert len(llm.calls)==2
    assert any('Split mixed-domain facts' in e for e in
               json.loads(llm.calls[1]['user_prompt'])['repair_errors'])
    repair=json.loads(llm.calls[1]['user_prompt'])
    assert repair['review_to_repair']['turn_reviews'][1]['clauses'][1]['fact_keys']==['F3']
    assert 'Preserve correctly extracted facts' in repair['repair_instruction']
    assert len(result.clinician_summary.facts)==len(good.facts)
    audit=state['interview_data']['summary_fact_review']
    assert audit['status']=='verified' and audit['category_policy']=='source_clause_categories_v2_information_and_profile'
    assert audit['attempts'][0]['rejected_review']['turn_reviews'][1]['clauses'][1]['category']=='social_exposure_diet'


def test_pure_unknown_cannot_be_labelled_reported_to_bypass_patient_gap_filter():
    state,session,output,review=scene()
    review.turn_reviews[0].clauses[1].information_state='uncertain'
    review.facts[1].display_role='routine_gap'
    errors=review_errors(state,session,output,review)
    assert any('only unknown/refused source units' in e for e in errors)
    assert any('pure gap display_role conflicts' in e for e in errors)


def test_hidden_pure_gap_needs_no_patient_wording_but_keeps_its_source_and_statement():
    state,session,output,review=scene()
    from core.interview.baseline_interview import BaselineFactStatus
    review.turn_reviews[0].clauses[1].information_state='uncertain'
    review.facts[1].status=BaselineFactStatus.UNCERTAIN
    review.facts[1].display_role='important_gap'
    review.facts[1].patient_text=None
    assert not review_errors(state,session,output,review)
    review.facts[1].display_role='safety_gap'
    assert any('patient_text is required' in e for e in review_errors(state,session,output,review))


@pytest.mark.parametrize('claim',[
    'Detail unknown; patient cannot perform the requested action now.',
    'Detail unknown; patient will provide it later.',
    'Detail unknown; patient agrees to obtain it.',
])
def test_unknown_source_does_not_establish_ability_intent_or_agreement(claim):
    state,session,output,review=scene()
    from core.interview.baseline_interview import BaselineFactStatus
    review.turn_reviews[0].clauses[1].information_state='uncertain'
    review.facts[1].status=BaselineFactStatus.UNCERTAIN
    review.facts[1].display_role='important_gap'
    review.facts[1].statement=claim
    assert any('extra ability, access, future action or agreement claim' in e
               for e in review_errors(state,session,output,review))
    review.facts[1].statement='Detail unknown; patient cannot recall it.'
    assert not review_errors(state,session,output,review)
    review.facts[1].statement='Whether the patient will perform an action is unknown.'
    assert not review_errors(state,session,output,review)
    review.facts[1].statement='Detail unknown; patient does not know and cannot perform the action now.'
    assert any('extra ability, access, future action or agreement claim' in e
               for e in review_errors(state,session,output,review))


def test_known_drug_with_unknown_dose_remains_a_substantive_patient_fact():
    state,session,output,review=scene()
    from core.app.summary_review import SourceClause
    session.transcript[1]['text']='I take Med A. The dose I do not remember. I drink tea.'
    review.turn_reviews[1].clauses.insert(1,SourceClause(
        quote='The dose I do not remember.',disposition='represented',category='medications',
        information_state='uncertain',fact_keys=['F3']))
    review.facts[2].statement='Takes Med A; dose unrecalled.'
    review.facts[2].patient_text='You take Med A but do not remember the dose.'
    assert not review_errors(state,session,output,review)


def test_profile_correction_must_not_absorb_other_history_from_the_same_answer():
    state,session,output,review=scene()
    review.facts[4].statement+=' Last period in May.'
    review.turn_reviews[2].clauses[1].fact_keys=['F5']
    assert any('one profile-only fact' in e for e in review_errors(state,session,output,review))


def test_profile_report_and_registration_correction_share_one_canonical_fact():
    state,session,output,review=scene()
    duplicate=review.facts[-1].model_copy(deep=True)
    duplicate.display_id='F9'
    duplicate.statement='Patient-reported pregnancy status: not pregnant.'
    review.facts.append(duplicate)
    review.turn_reviews[2].clauses[-1].fact_keys.append('F9')
    assert any('duplicate profile-only fact' in e for e in review_errors(state,session,output,review))


def test_reviewed_gaps_are_preserved_for_physician_but_not_patient_confirmation():
    state,session,output,review=scene()
    from core.interview.baseline_interview import BaselineFactStatus
    session.transcript[0]['text']='The rash itches. I do not know what makes it worse.'
    review.turn_reviews[0].clauses[1].quote='I do not know what makes it worse.'
    review.turn_reviews[0].clauses[1].information_state='uncertain'
    fact=review.facts[1]
    fact.statement='Aggravating factors unknown.'
    fact.patient_text='You do not know what makes it worse.'
    fact.status=BaselineFactStatus.UNCERTAIN
    fact.display_role='important_gap'
    review.display_groups=[]
    result,llm=invoke(state,session,output,review)
    assert state['interview_data']['summary_fact_review']['status']=='verified'
    content=map_summary(state,result.clinician_summary)
    state['interview_data']['summary_display_policy']=summary_display_policy(state,result.clinician_summary,content)
    apply_patient_display(state,result.clinician_summary)
    assert 'what makes it worse' not in result.clinician_summary.patient_facing_summary
    doctor=enrich_physician_package(state,content)['physician_summary']
    assert 'Information to verify' in doctor and 'Aggravating factors unknown.' in doctor
    assert 'Your last period was in May.' in result.clinician_summary.patient_facing_summary
    assert 'LMP in May.' in doctor and 'No recent menstrual period.' in doctor
    assert any(f['value']=='Aggravating factors unknown.' for f in content['facts'])


def test_known_request_is_visible_even_when_a_separate_result_status_is_unknown():
    state,session,output,review=scene()
    from core.interview.baseline_interview import BaselineFactStatus
    session.transcript[0]['text']='Please ask the doctor if a test is needed. I do not know if a result is available.'
    review.turn_reviews[0].clauses[0].quote='Please ask the doctor if a test is needed.'
    review.turn_reviews[0].clauses[1].quote='I do not know if a result is available.'
    review.turn_reviews[0].clauses[1].information_state='uncertain'
    review.facts[0].statement='Patient requests clarification about whether a test is needed.'
    review.facts[0].patient_text='You would like the clinician to check whether a test is needed.'
    review.facts[1].statement='Test-result availability unknown.'
    review.facts[1].patient_text='You do not know whether a result is available.'
    review.facts[1].status=BaselineFactStatus.UNCERTAIN
    review.facts[1].display_role='important_gap'
    review.display_groups=[]
    result,_=invoke(state,session,output,review)
    assert state['interview_data']['summary_fact_review']['status']=='verified'
    content=map_summary(state,result.clinician_summary)
    state['interview_data']['summary_display_policy']=summary_display_policy(state,result.clinician_summary,content)
    apply_patient_display(state,result.clinician_summary)
    assert 'You would like the clinician to check whether a test is needed.' in result.clinician_summary.patient_facing_summary
    assert 'whether a result is available' not in result.clinician_summary.patient_facing_summary
    doctor=enrich_physician_package(state,content)['physician_summary']
    assert 'Patient requests clarification about whether a test is needed.' in doctor
    assert 'Test-result availability unknown.' in doctor


class FakeLLM:
    def __init__(self,review,fail=False): self.review,self.fail,self.calls=review,fail,[]
    def generate_structured(self,**kwargs):
        self.calls.append(kwargs)
        if self.fail: raise RuntimeError('Synthetic outage')
        if kwargs['response_model'] is SummaryDisplayRepair:
            return SummaryDisplayRepair(display_groups=[])
        return self.review.model_copy(deep=True)


def invoke(state,session,output,review,fail=False):
    llm=FakeLLM(review,fail)
    result=review_summary(SimpleNamespace(llm=llm),session,state,output)
    return result,llm


@pytest.mark.parametrize('kind,status,expected',[
    ('record','reported','record_supplied'),
    ('record','denied','record_supplied'),
    ('device_measurement','reported','measured'),
    ('manual_measurement','reported','measured'),
    ('device_measurement','record_supplied','measured'),
    ('record','measured','record_supplied'),
    ('record','uncertain','uncertain'),
    ('record','conflicting','conflicting'),
])
def test_known_fact_evidence_status_uses_actual_source_kind_not_wording(kind,status,expected):
    state,session,output,review=scene()
    fact=review.facts[0]
    fact.source_turn_ids=['EXTRA']
    fact.status=type(fact.status)(status)
    if status=='uncertain':
        fact.display_role='important_gap'
    state['interview_data']['evidence']['EXTRA']=[dict(kind=kind,source_id='original-source')]
    before=fact.model_dump(mode='json')
    normalized,notes=normalize_review(review,[],state['interview_data']['evidence'],session.patient_context)
    actual=normalized.facts[0].model_dump(mode='json')
    assert actual['status']==expected
    assert {k:v for k,v in actual.items() if k!='status'}=={k:v for k,v in before.items() if k!='status'}
    assert review.facts[0].model_dump(mode='json')==before
    assert any(note.get('kind')=='evidence_status_normalized' for note in notes)==(status!=expected)


def test_mixed_or_missing_source_does_not_get_relabelled_as_record_only():
    state,session,output,review=scene()
    fact=review.facts[0]
    fact.source_turn_ids=['P1','R1']
    normalized,_=normalize_review(review,[],state['interview_data']['evidence'],session.patient_context)
    assert normalized.facts[0].status.value=='reported'
    fact.source_turn_ids=['R1','missing']
    normalized,_=normalize_review(review,[],state['interview_data']['evidence'],session.patient_context)
    assert normalized.facts[0].status.value=='reported'


@pytest.mark.parametrize('quote,source,expected',[
    ('and The rash itches.','The rash itches. I can sleep normally.','The rash itches.'),
    ('but The rash itches.','The rash itches. I can sleep normally.','The rash itches.'),
    ('and The rash itches.','The rash itches. The rash itches.','and The rash itches.'),
    ('and The rash itches.','The rash does not itch.','and The rash itches.'),
])
def test_only_uniquely_verbatim_quote_tail_can_lose_an_added_connective(quote,source,expected):
    state,session,output,review=scene()
    session.transcript[0]['text']=source
    review.turn_reviews[0].clauses[0].quote=quote
    before=deepcopy(review.facts)
    normalized,notes=normalize_review(review,[],state['interview_data']['evidence'],
        session.patient_context,turns=session.transcript)
    assert normalized.turn_reviews[0].clauses[0].quote==expected
    assert normalized.facts==before
    assert any(note.get('kind')=='quote_connective_repaired' for note in notes)==(quote!=expected)


@pytest.mark.parametrize('quote,expected',[
    ('I can walk a short distance, but I do not know whether that is normal.','known'),
    ('I do not know if I can walk a short distance.','uncertain'),
    ('I can only guess whether I can walk a short distance.','uncertain'),
    ('I can only say that I do not know.','uncertain'),
])
def test_qualified_direct_ability_is_not_a_pure_unknown_but_epistemic_replies_remain_unknown(quote,expected):
    from core.app.summary_review import SourceClause
    state,session,output,review=scene()
    session.transcript[0]['text']=quote
    review.turn_reviews[0].clauses=[SourceClause(quote=quote,disposition='represented',
        category='history_of_present_illness',information_state='uncertain',fact_keys=['F1'])]
    before=deepcopy(review.facts)
    normalized,_=normalize_review(review,[],state['interview_data']['evidence'],
        session.patient_context,turns=session.transcript)
    assert normalized.turn_reviews[0].clauses[0].information_state==expected
    assert normalized.facts==before


def test_record_display_selection_excludes_retained_old_facts_even_with_identical_wording():
    state,session,output,review=scene()
    result,_=invoke(state,session,output,review)
    content=map_summary(state,result.clinician_summary)
    current=deepcopy(content['facts'])
    old=deepcopy(current[0])
    old['fact_id']='old-fact-with-different-source'
    old['source_refs']=[dict(kind='record',source_id='unrelated-document',
        record_table='documents',field_path=None,version=None,occurred_at=None)]
    content['facts'].append(old)
    policy=summary_display_policy(state,result.clinician_summary,content)
    assert set(policy['current_summary_fact_ids'])=={fact['fact_id'] for fact in current}
    assert old['fact_id'] not in policy['current_summary_fact_ids']
    assert old in content['facts']  # evidence history is not deleted
    assert policy['physician_records_policy']=='selected_current_facts_not_already_displayed'


@pytest.mark.parametrize('source,statement,blocked',[
    ("I ate soup. I don't know if others had it.",'Unknown whether others had the same meal.',False),
    ("I ate soup. I don't know if others had it.",'Unknown whether others developed symptoms.',True),
    ("I don't know if my brother became sick.",'Unknown whether my brother became sick.',False),
    ('I do not know if a result is available.','Result availability unknown.',False),
])
def test_explicit_unknown_does_not_license_an_unstated_outcome(source,statement,blocked):
    from core.app.summary_review import SourceClause
    state,session,output,review=scene()
    session.transcript[0]['text']=source
    fact=review.facts[0]
    fact.statement=statement
    fact.category='social_exposure_diet'
    fact.status=type(fact.status)('uncertain')
    fact.display_role='important_gap';fact.patient_text=None
    review.turn_reviews[0].clauses=[SourceClause(quote=source,disposition='represented',
        category=fact.category,information_state='uncertain',fact_keys=[fact.display_id])]
    errors=review_errors(state,session,output,review)
    assert any('explicit unknown proposition adds content' in e for e in errors)==blocked


@pytest.mark.parametrize('record,statement,blocked',[
    ({'dose':'100 mcg/actuation'},'Med A 100 mcg per actuation, prescribed as needed.',False),
    ({'dose':'100 mcg/actuation'},'Med A prescribed as needed.',True),
    ({'dose':'100 mcg/actuation'},'Med A 100 mg per actuation, prescribed as needed.',True),
    ({'extracted_text':'medication_history: Med A 100 mcg/actuation prescribed as needed.'},'Med A prescribed as needed.',True),
    ({'extracted_text':'A multi-topic letter with lab value 100 mg/dL.'},'Med A prescribed as needed.',False),
])
def test_selected_simple_prescription_retains_documented_strength_without_using_unrelated_numbers(record,statement,blocked):
    state,session,output,review=scene()
    fact=review.facts[0]
    fact.category='medications';fact.statement=statement;fact.source_turn_ids=['RX']
    state['interview_data']['evidence']['RX']=[dict(kind='record',source_id='original-prescription')]
    session.patient_context['api_record_evidence']=[dict(turn_id='RX',record=record)]
    errors=review_errors(state,session,output,review)
    assert any('documented strength/unit' in e for e in errors)==blocked


@pytest.mark.parametrize('category,blocked',[
    ('medications',False),('past_medical_history',True),('history_of_present_illness',True),
])
def test_typed_medication_metadata_cannot_be_mixed_into_another_fact_domain(category,blocked):
    state,session,output,review=scene()
    fact=review.facts[0]
    fact.category=category;fact.source_turn_ids=['RX']
    state['interview_data']['evidence']['RX']=[dict(kind='record',source_id='rx',
        record_table='documents')]
    session.patient_context['api_record_evidence']=[dict(turn_id='RX',record=dict(
        extracted_text='medication_history_outdated_requires_verification: Older medication list.'))]
    errors=review_errors(state,session,output,review)
    assert any('typed medications record is mixed' in e for e in errors)==blocked


@pytest.mark.parametrize('source,statement,blocked',[
    ('I ate soup yesterday.','Ate soup before the illness.',True),
    ('I ate soup yesterday.','Ate soup before the stomach pain started.',True),
    ('I ate soup yesterday.','Ate soup before the diarrhea started.',True),
    ('I ate soup before the pain began.','Ate soup before the illness.',False),
    ('I ate soup yesterday.','Ate soup yesterday.',False),
])
def test_relative_onset_order_requires_a_stated_sequence(source,statement,blocked):
    state,session,output,review=scene()
    session.transcript[0]['text']=source
    review.facts[0].statement=statement
    errors=review_errors(state,session,output,review)
    assert any('relative timing/order was added' in e for e in errors)==blocked


@pytest.mark.parametrize('statement,blocked',[
    ('Cough improving; no wheezing today.',True),
    ('No fever.',True),
    ('Cough improving; patient is not wheezing today.',True),
    ('Cough improving; the patient reports no wheezing today.',True),
    ('No change since onset.',False),
    ('Pain is diffuse, not localized.',False),
    ('No relief with rest.',False),
])
def test_hpi_current_symptom_denials_are_split_without_moving_course_or_modifiers(statement,blocked):
    state,session,output,review=scene()
    review.facts[0].category='history_of_present_illness'
    review.facts[0].statement=statement
    errors=review_errors(state,session,output,review)
    assert any('split the standalone symptom denial' in e for e in errors)==blocked


def test_pure_unknown_previous_episode_question_does_not_assert_temporal_order():
    state,session,output,review=scene()
    review.facts[0].statement='Whether similar symptoms occurred before is unknown.'
    review.facts[0].status=type(review.facts[0].status)('uncertain')
    review.facts[0].display_role='important_gap'
    assert not any('relative timing/order was added' in e for e in review_errors(state,session,output,review))


def test_generic_unknown_multi_domain_source_is_projected_without_changing_facts():
    from core.app.summary_review import SourceClause
    state,session,output,review=scene()
    quote="I'm not really sure about that."
    session.transcript[0]['text']=quote
    for fact in review.facts[:2]:
        fact.status=type(fact.status)('uncertain')
        fact.display_role='important_gap'
    review.facts[1].category='past_medical_history'
    review.turn_reviews[0].clauses=[SourceClause(quote=quote,disposition='represented',
        category=None,information_state='uncertain',fact_keys=['F1','F2'])]
    before=deepcopy(review.facts)
    normalized,notes=normalize_review(review,[],state['interview_data']['evidence'],
        session.patient_context,turns=session.transcript)
    clauses=normalized.turn_reviews[0].clauses
    assert {c.category for c in clauses}=={'history_of_present_illness','past_medical_history'}
    assert all(c.quote==quote and c.information_state=='uncertain' for c in clauses)
    assert normalized.facts==before
    assert any(n['kind']=='generic_unknown_domains_projected' for n in notes)


def test_only_literal_connectives_are_restored_not_omitted_clinical_negations():
    from core.app.summary_review import SourceClause
    state,session,output,review=scene()
    session.transcript[0]['text']='No fever and not nauseated.'
    review.turn_reviews[0].clauses=[
        SourceClause(quote='No fever',disposition='represented',fact_keys=['F1'],
                     category='history_of_present_illness',information_state='known'),
        SourceClause(quote='nauseated.',disposition='represented',fact_keys=['F2'],
                     category='history_of_present_illness',information_state='known')]
    before=deepcopy(review.facts)
    normalized,notes=normalize_review(review,[],state['interview_data']['evidence'],
        session.patient_context,turns=session.transcript)
    restored=[c.quote for c in normalized.turn_reviews[0].clauses if c.disposition=='non_clinical']
    assert restored==['and']
    assert 'not' not in restored and normalized.facts==before
    assert any(n['kind']=='connective_quote_coverage_restored' for n in notes)
    draft=[dict(f.model_dump(),display_id='D'+str(i+1)) for i,f in enumerate(output.clinician_summary.facts)]
    assert any('P1: quoted clause review omitted words' in error for error in
        validate_review(normalized,session.transcript,draft,state['interview_data']['evidence'],session.patient_context))


def test_summary_flags_have_no_unsourced_clinical_inference_channel():
    state,session,output,review=scene()
    factual=review.facts[0].statement
    system_flag='Saved authoritative alert requiring clinician review.'
    inferred='Reduced urine frequency; volume assessment is recommended.'
    review.safety_flags=[factual,inferred,system_flag,factual]
    before=deepcopy(review)
    normalized,notes=normalize_review(review,[],state['interview_data']['evidence'],
        session.patient_context,authoritative_safety_flags=[system_flag])
    assert normalized.safety_flags==[factual,system_flag]
    assert normalized.facts==before.facts and review==before
    excluded=[note for note in notes if note['kind']=='untraced_summary_safety_flag_excluded']
    assert excluded[0]['original']==inferred


@pytest.mark.parametrize('outcome', ['complete', 'partial', 'incomplete', 'error'])
def test_bounded_patient_presentation_refinement_preserves_canonical_facts(outcome):
    import json
    from core.interview.baseline_interview import SummaryDisplayGroup
    state, session, output, review = scene()
    before = deepcopy(review.facts)
    review.display_groups.append(SummaryDisplayGroup(audience='patient', category='symptoms',
        fact_keys=['F1', 'F2'], text='The rash itches, but you can sleep normally.'))
    patient_groups = [SummaryDisplayGroup(audience='patient', category=f.category,
        fact_keys=[f.display_id], text=f.patient_text) for f in review.facts]
    patient_groups[:2] = [SummaryDisplayGroup(audience='patient',
        category='history_of_present_illness', fact_keys=['F1', 'F2'],
        text='The rash itches, but you can sleep normally.')]

    class PresentingLLM:
        def __init__(self):
            self.calls = []

        def generate_structured(self, **kwargs):
            self.calls.append(kwargs)
            if kwargs['response_model'] is SummaryEvidenceReview:
                return review.model_copy(deep=True)
            payload = json.loads(kwargs['user_prompt'])
            assert payload['mode'] == 'patient_display_repair'
            assert 'transcript' not in payload and 'draft_facts' not in payload
            if outcome == 'error':
                raise RuntimeError('Simulated unavailable formatting call')
            return SummaryDisplayRepair(display_groups=(patient_groups if outcome == 'complete'
                else patient_groups[:1] if outcome == 'partial' else []))

    llm = PresentingLLM()
    result = review_summary(SimpleNamespace(llm=llm), session, state, output)
    assert len(llm.calls) == (3 if outcome in {'partial', 'incomplete'} else 2)
    assert [f.statement for f in result.clinician_summary.facts] == [f.statement for f in before]
    assert [f.source_turn_ids for f in result.clinician_summary.facts] == [f.source_turn_ids for f in before]
    assert 'sleep normally' in result.clinician_summary.patient_facing_summary
    assert 'Med A' in result.clinician_summary.patient_facing_summary
    audit = state['interview_data']['summary_fact_review']['patient_display_refinement']
    assert audit['maximum_calls'] == 2
    assert audit['result'] == ({'complete': 'grouped', 'partial': 'partial_grouping_with_atomic_fallback'}
                              .get(outcome, 'original_groups_and_atomic_fallback'))
    assert not [g for g in result.clinician_summary.display_groups
                if g.audience == 'physician' and 'Unsupported' in g.text]


def test_complete_patient_refinement_can_increase_bullet_count_for_clarity():
    from core.interview.baseline_interview import SummaryDisplayGroup
    state, session, output, review = scene()
    review.display_groups.extend([
        SummaryDisplayGroup(audience='patient', category='history_of_present_illness',
            fact_keys=['F1', 'F2'], text='The rash itches, but you can sleep normally.'),
        SummaryDisplayGroup(audience='patient', category='history_of_present_illness',
            fact_keys=['F404'], text='Invalid unreferenced display group.')])
    singles = [SummaryDisplayGroup(audience='patient', category=f.category,
        fact_keys=[f.display_id], text=f.patient_text) for f in review.facts]

    class ClarifyingLLM:
        def __init__(self):
            self.calls = []

        def generate_structured(self, **kwargs):
            self.calls.append(kwargs)
            return (review.model_copy(deep=True) if kwargs['response_model'] is SummaryEvidenceReview
                    else SummaryDisplayRepair(display_groups=singles))

    llm = ClarifyingLLM()
    result = review_summary(SimpleNamespace(llm=llm), session, state, output)
    assert len(llm.calls) == 2
    audit = state['interview_data']['summary_fact_review']['patient_display_refinement']
    assert audit['result'] == 'grouped'
    assert audit['symptoms_bullets_after'] == 2
    assert len([g for g in result.clinician_summary.display_groups if g.audience == 'patient']) == 8


def test_physician_display_repair_keeps_patient_semantic_groups():
    from core.interview.baseline_interview import SummaryDisplayGroup
    state, session, output, review = scene()
    correct_physician = [g.model_copy(deep=True) for g in review.display_groups]
    review.display_groups[0].text += ' Unsupported severe disease.'
    review.display_groups.append(SummaryDisplayGroup(audience='patient',
        category='history_of_present_illness', fact_keys=['F1', 'F2'],
        text='The rash itches, but you can sleep normally.'))

    class RepairingLLM:
        def __init__(self):
            self.calls = []

        def generate_structured(self, **kwargs):
            self.calls.append(kwargs)
            if kwargs['response_model'] is SummaryEvidenceReview:
                return review.model_copy(deep=True)
            return SummaryDisplayRepair(display_groups=correct_physician)

    llm = RepairingLLM()
    result = review_summary(SimpleNamespace(llm=llm), session, state, output)
    assert len(llm.calls) == 2
    assert any(g.audience == 'patient' for g in result.clinician_summary.display_groups)
    assert 'The rash itches, but you can sleep normally.' in result.clinician_summary.patient_facing_summary
    assert result.clinician_summary.patient_facing_summary.count('sleep normally') == 1


def test_review_restores_omitted_facts_splits_domains_and_reconciles_profile_without_optional_tags():
    state,session,output,review=scene()
    original_context=deepcopy(state['context']);original_draft=deepcopy(output.clinician_summary.facts)
    result,llm=invoke(state,session,output,review)
    assert len(llm.calls)==1
    assert state['interview_data']['summary_fact_review']['status']=='verified'
    assert state['interview_data']['summary_fact_review']['presentation_status']=='synthesized'
    content=map_summary(state,result.clinician_summary)
    state['interview_data']['summary_display_policy']=summary_display_policy(state,result.clinician_summary,content)
    apply_patient_display(state,result.clinician_summary)
    patient=result.clinician_summary.patient_facing_summary
    for text in ['You can sleep normally.','You have not had a period recently.','You take Med A.','You drink tea.']:
        assert text in patient
    assert 'Medications:\n\n- You take Med A.' in patient
    assert 'Social history:\n\n- You drink tea.' in patient
    physician=enrich_physician_package(state,content)['physician_summary']
    assert 'Age: 29 years' in physician and 'Pregnancy status: not pregnant' in physician
    assert 'Age: 28 years' not in physician and 'prefer not to say' not in physician
    assert state['context']==original_context and output.clinician_summary.facts==original_draft
    assert state['interview_data']['summary_display_policy']['patient_display_mode']=='reviewed_groups_with_atomic_fallback'
    assert len(state['interview_data']['summary_fact_review']['draft_facts'])==3


@pytest.mark.parametrize('problem',['omitted_clause','invented_quote','missing_turn','missing_profile','missing_draft','bad_source','first_person','long_atom'])
def test_review_rejects_incomplete_or_unverifiable_claims(problem):
    state,session,output,review=scene()
    if problem=='omitted_clause':review.turn_reviews[2].clauses.pop(2)
    elif problem=='invented_quote':review.turn_reviews[0].clauses[0].quote='The rash has spread.'
    elif problem=='missing_turn':review.turn_reviews.pop()
    elif problem=='missing_profile':review.profile_reviews.pop()
    elif problem=='missing_draft':review.draft_fact_reviews.pop()
    elif problem=='first_person':review.facts[0].patient_text='I have a rash.'
    elif problem=='long_atom':review.facts[0].patient_text='A long description ' * 30
    else:review.facts[0].source_turn_ids=['P404']
    draft=[dict(f.model_dump(),display_id='D'+str(i+1)) for i,f in enumerate(output.clinician_summary.facts)]
    assert validate_review(review,session.transcript,draft,state['interview_data']['evidence'],session.patient_context)


def test_review_failure_is_bounded_preserves_draft_and_marks_quality_unverified():
    state,session,output,review=scene()
    before=deepcopy(output.clinician_summary.facts)
    result,llm=invoke(state,session,output,review,fail=True)
    assert len(llm.calls)==3 and result.review_required
    assert result.clinician_summary.facts==before
    assert state['interview_data']['summary_fact_review']['status']=='unverified'
    assert any('completeness could not be verified' in warning for warning in result.generation_warnings)


def test_bad_display_groups_are_repaired_once_without_restarting_interview_or_discarding_facts():
    state,session,output,review=scene()
    review.display_groups=[]
    result,llm=invoke(state,session,output,review)
    assert len(llm.calls)==2 and llm.calls[-1]['response_model'] is SummaryDisplayRepair
    assert len(result.clinician_summary.facts)==8
    assert state['interview_data']['summary_fact_review']['presentation_status']=='partial_fallback'
    assert 'source_turn_ids' in llm.calls[-1]['user_prompt']


def test_acute_and_chronic_medications_both_keep_their_own_section():
    state,session,output,review=scene()
    review.facts[2].history_element='intervention'
    partitions=_partitions(SimpleNamespace(facts=review.facts))
    hpi=next(p for p in partitions if 'F1' in p['fact_keys'])
    assert 'F3' not in hpi['fact_keys'] and 'F4' not in hpi['fact_keys']
    assert next(p for p in partitions if 'F3' in p['fact_keys'])['category']=='medications'
    review.facts[2].history_element=None
    partitions=_partitions(SimpleNamespace(facts=review.facts))
    assert 'F3' not in next(p for p in partitions if 'F1' in p['fact_keys'])['fact_keys']


def test_readings_and_profile_metadata_are_not_mislabeled_unsupported():
    state,session,output,review=scene()
    review.draft_fact_reviews[-1].outcome='profile_metadata'
    draft=[dict(f.model_dump(),display_id='D'+str(i+1)) for i,f in enumerate(output.clinician_summary.facts)]
    assert not validate_review(review,session.transcript,draft,state['interview_data']['evidence'],session.patient_context)
    review.draft_fact_reviews[0].outcome='stored_measurement'
    assert any('stored_measurement' in error for error in validate_review(review,session.transcript,draft,
        state['interview_data']['evidence'],session.patient_context))


def test_primary_source_path_needs_no_prose_draft_or_draft_mapping():
    state,session,output,review=scene()
    output.clinician_summary.facts=[]
    review.draft_fact_reviews=[]
    result,llm=invoke(state,session,output,review)
    assert state['interview_data']['summary_fact_review']['status']=='verified'
    assert len(llm.calls)==1 and len(result.clinician_summary.facts)==8


def test_reported_status_format_is_normalized_without_changing_evidence_status():
    state,session,output,review=scene()
    review.profile_reviews[2].value='not_pregnant_reported'
    fixed,notes=normalize_review(review,[],state['interview_data']['evidence'],session.patient_context)
    assert fixed.profile_reviews[2].value=='not_pregnant' and notes
    assert fixed.facts==review.facts
    assert review.profile_reviews[2].value=='not_pregnant_reported'


@pytest.mark.parametrize('alias,canonical',[('pregnant_no','not_pregnant'),('pregnant_yes','pregnant')])
def test_pregnancy_boolean_style_alias_is_representation_only(alias,canonical):
    state,session,output,review=scene()
    review.profile_reviews[2].value=alias
    fixed,notes=normalize_review(review,[],state['interview_data']['evidence'],session.patient_context)
    assert fixed.profile_reviews[2].value==canonical
    assert fixed.facts==review.facts  # no new clinical fact inferred from the alias
    assert notes and review.profile_reviews[2].value==alias


def test_profile_review_schema_constrains_enum_values_instead_of_only_describing_them():
    from core.app.summary_review import ProfileReview
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        ProfileReview(field='pregnancy_status',outcome='corrected',
                      value='invented_pregnancy_value',fact_keys=['F1'])
    assert ProfileReview(field='age',outcome='corrected',value='29',fact_keys=['F1']).value=='29'


def test_patient_wording_and_physician_speculation_are_display_only():
    from core.interview.summary_presentation import patient_clause_text
    from core.app.physician_summary import _clean_statement
    assert patient_clause_text('Reports she is not pregnant.')=='You report that you are not pregnant.'
    assert patient_clause_text('Takes Trust pills.')=='You take Trust pills.'
    assert patient_clause_text("Hasn't taken anything.")=="You haven't taken anything."
    assert patient_clause_text("You take pills but doesn't remember the dose.")=="You take pills but you don't remember the dose."
    assert _clean_statement('Dose unrecalled, and the clinician may check the pack later.',{})=='Dose unrecalled.'
    assert 'may have prescribed' in _clean_statement('The doctor may have prescribed this last year.',{})
    assert 'asks whether' in _clean_statement('She asks whether the doctor can review the dose.',{})


def test_reviewed_unknown_defaults_to_handoff_gap_without_changing_clinical_content():
    state,session,output,review=scene()
    # model_copy avoids changing the input; representation normalization is
    # tested here independently of clinical source entailment.
    from core.interview.baseline_interview import BaselineFactStatus
    review.facts[0].status=BaselineFactStatus.UNCERTAIN
    fixed,notes=normalize_review(review,[],state['interview_data']['evidence'],session.patient_context)
    assert fixed.facts[0].display_role=='important_gap'
    assert fixed.facts[0].statement==review.facts[0].statement
    assert fixed.facts[0].source_turn_ids==review.facts[0].source_turn_ids
    assert review.facts[0].display_role=='clinical_fact'


def test_explicit_associated_symptom_denial_has_its_own_category_but_modifiers_stay_hpi():
    state,session,output,review=scene()
    from core.interview.baseline_interview import BaselineFactStatus
    review.facts[0].status=BaselineFactStatus.DENIED
    review.facts[0].history_element='associated_symptoms'
    review.facts[1].status=BaselineFactStatus.DENIED
    review.facts[1].history_element='relieving'
    fixed,notes=normalize_review(review,[],state['interview_data']['evidence'],session.patient_context)
    assert fixed.facts[0].category=='pertinent_negatives'
    assert fixed.facts[1].category=='history_of_present_illness'


@pytest.mark.parametrize("target", ["statement", "patient_text"])
def test_observed_earlier_and_current_pain_cannot_become_improvement(target):
    state, session, output, review = scene()
    session.transcript[0]["text"] = "The rash itches. It itched earlier and still itches now. I can sleep normally."
    review.turn_reviews[0].clauses[0].quote = "The rash itches. It itched earlier and still itches now."
    setattr(review.facts[0], target, "The rash was worse earlier, still itchy now.")
    assert any("trend/comparison lacks explicit" in e for e in review_errors(state, session, output, review))
    session.transcript[0]["text"] = session.transcript[0]["text"].replace("itched earlier", "was worse earlier")
    review.turn_reviews[0].clauses[0].quote = review.turn_reviews[0].clauses[0].quote.replace("itched earlier", "was worse earlier")
    assert not any("trend/comparison lacks explicit" in e for e in review_errors(state, session, output, review))


@pytest.mark.parametrize("target", ["statement", "patient_text"])
def test_negative_belief_qualifier_survives_in_both_audience_atoms(target):
    state, session, output, review = scene()
    session.transcript[0]["text"] = "I don't think the rash itches. I can sleep normally."
    review.turn_reviews[0].clauses[0].quote = "I don't think the rash itches."
    review.facts[0].statement = "Does not think the rash itches."
    review.facts[0].patient_text = "You don't think the rash itches."
    setattr(review.facts[0], target, "No rash itching.")
    assert any("negative-belief qualification" in e for e in review_errors(state, session, output, review))


def test_pregnancy_belief_cannot_disappear_into_medication_purpose():
    state, session, output, review = scene()
    session.transcript[1]["text"] = "I take Med A so I don't think I'm pregnant. I drink tea."
    review.turn_reviews[1].clauses[0].quote = "I take Med A so I don't think I'm pregnant."
    assert any("pregnancy-status belief" in e for e in review_errors(state, session, output, review))
