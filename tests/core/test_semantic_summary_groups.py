"""Semantic display groups preserve raw atoms/sources and fail open on bad coverage."""
from copy import deepcopy

from core.interview.baseline_interview import (BaselineClinicianSummary, BaselineSummaryFact,
    PhysicianSummarySection, SummaryDisplayGroup)
from core.app.summary_mapping import (apply_patient_display, map_summary, summary_display_policy,
    semantic_display_groups, repair_summary_mapping)
from core.app.physician_summary import build_physician_summary_text


def example():
    state = dict(summary_history=[], measurements=[], safety={}, audit=[],
        context=dict(consent_recording=False), interview_data=dict(safety_flags=[], evidence={
            'P1':[dict(kind='patient_message',source_id='answer-1',occurred_at=None,
                field_path=None,record_table=None,version=None)]}))
    facts = [BaselineSummaryFact(category=c, statement=t, status=s,source_turn_ids=['P1'])
        for c,t,s in [('chief_complaint','Intermittent racing heart.','reported'),
                     ('chief_complaint','Main concern is the racing heart.','reported'),
                     ('history_of_present_illness','New episodes resolve on their own.','reported'),
                     ('history_of_present_illness','Weight loss of 5 kg over 2 months.','reported')]]
    for i,fact in enumerate(facts): fact.display_id='F'+str(i)
    summary = BaselineClinicianSummary(patient_summary_points=['Temporary.'],chief_concern='Concern',
        concise_narrative='Narrative.',facts=facts,physician_summary_sections=[
            PhysicianSummarySection(heading='Consultation context',points=['Intake.'])],
        display_groups=[
            SummaryDisplayGroup(audience='patient',category='chief_complaint',fact_keys=['F0','F1','F2'],
                text='You have new episodes of a racing heart that come and go and settle on their own.'),
            SummaryDisplayGroup(audience='patient',category='history_of_present_illness',fact_keys=['F3'],
                text='You lost 5 kg over 2 months.'),
            SummaryDisplayGroup(audience='physician',category='chief_complaint',fact_keys=['F0','F1'],
                text='Intermittent palpitations.'),
            SummaryDisplayGroup(audience='physician',category='history_of_present_illness',fact_keys=['F2','F3'],
                text='New self-limiting episodes, with weight loss of 5 kg over 2 months.')])
    return state,summary


def test_same_call_semantic_merge_removes_recaps_without_changing_so_or_facts():
    state,summary=example();before=deepcopy(summary.facts)
    content=map_summary(state,summary);original=deepcopy(content)
    apply_patient_display(state,summary)
    state['interview_data']['summary_display_policy']=summary_display_policy(state,summary,content)
    patient=summary.patient_facing_summary;doctor=build_physician_summary_text(content,state)
    assert patient.count('racing heart')==1
    assert 'new episodes' in patient and 'settle on their own' in patient
    assert '5 kg over 2 months' in patient and '5 kg over 2 months' in doctor
    assert 'Main concern is the racing heart.' not in doctor
    assert 'Intermittent palpitations.' in doctor
    assert summary.facts==before and content==original
    for audit in state['interview_data']['summary_display_policy']['semantic_grouping'].values():
        assert audit['fallback_fact_indices']==[] and audit['rejected_groups']==[]


def test_uncovered_atoms_are_appended_not_dropped():
    state,summary=example()
    summary.display_groups=summary.display_groups[:1]
    apply_patient_display(state,summary)
    assert 'Weight loss of 5 kg over 2 months' in summary.patient_facing_summary
    _,audit=semantic_display_groups(summary,'patient')
    assert audit['fallback_fact_indices']==[3]
    assert 'Current concern:' not in summary.patient_facing_summary


def test_wrong_indices_status_mixing_and_changed_numbers_fail_open():
    state,summary=example()
    summary.facts[1]=BaselineSummaryFact(**{**summary.facts[1].model_dump(),'status':'record_supplied'})
    summary.display_groups=[
        SummaryDisplayGroup(audience='patient',category='chief_complaint',fact_keys=['F0','F1'],text='No palpitations.'),
        SummaryDisplayGroup(audience='patient',category='history_of_present_illness',fact_keys=['F3'],text='You lost 6 kg over 2 months.'),
        SummaryDisplayGroup(audience='patient',category='chief_complaint',fact_keys=['F99'],text='Unsupported.')]
    groups,audit=semantic_display_groups(summary,'patient')
    assert groups==[]
    assert {v['reason'] for v in audit['rejected_groups']}=={
        'mixed_evidence_statuses','numeric_detail_mismatch','invalid_or_ineligible_fact_indices'}
    apply_patient_display(state,summary)
    assert '5 kg over 2 months' in summary.patient_facing_summary
    assert '6 kg' not in summary.patient_facing_summary and 'Unsupported.' not in summary.patient_facing_summary


def test_repair_preserves_stable_group_keys_and_discards_groups_touching_removed_facts():
    state,summary=example()
    summary.facts[1].source_turn_ids=['P404']
    repaired,actions=repair_summary_mapping(state,summary)
    assert len(repaired.facts)==3
    patient_groups=[g for g in repaired.display_groups if g.audience=='patient']
    assert len(patient_groups)==1 and patient_groups[0].fact_keys==['F3']
    assert repaired.facts[2].statement=='Weight loss of 5 kg over 2 months.'
    assert any(a['action']=='display_group_removed' for a in actions)
    assert 'racing heart' in repaired.patient_facing_summary


def test_unknown_group_cannot_hide_a_reported_fact_and_duplicate_index_is_rejected():
    state,summary=example()
    summary.display_groups.append(SummaryDisplayGroup(audience='patient',category='chief_complaint',
        fact_keys=['F0'],text='You have another condition.'))
    _,audit=semantic_display_groups(summary,'patient')
    assert audit['rejected_groups'][-1]['reason']=='fact_already_displayed'


def test_doctor_rejects_stale_group_mapping_against_different_content():
    state,summary=example();content=map_summary(state,summary)
    state['interview_data']['summary_display_policy']=summary_display_policy(state,summary,content)
    changed=deepcopy(content)
    changed['subjective']['chief_complaint']=[]
    assert 'Intermittent palpitations.' not in build_physician_summary_text(changed,state)


def test_singleton_display_reuses_original_wording_instead_of_adding_claims():
    state,summary=example()
    summary.display_groups=[SummaryDisplayGroup(audience='physician',category='history_of_present_illness',
        fact_keys=['F3'],text='Weight loss of 5 kg over 2 months; no new concerns or changes.')]
    groups,_=semantic_display_groups(summary,'physician')
    assert groups[0].text=='Weight loss of 5 kg over 2 months.'


def reviewed_patient_example():
    state, summary = example()
    state['interview_data']['summary_fact_review'] = {'status': 'verified'}
    rows = [
        ('chief_complaint', 'You have pain when you pee.'),
        ('history_of_present_illness', 'The pain started yesterday and has stayed the same.'),
        ('pertinent_negatives', 'You have no fever or chills.'),
    ]
    summary.facts = [BaselineSummaryFact(category=c, statement=t, patient_text=t,
        display_id='F'+str(i), source_turn_ids=['P1'], status='reported')
        for i, (c, t) in enumerate(rows)]
    summary.display_groups = [SummaryDisplayGroup(audience='patient', category='chief_complaint',
        fact_keys=['F0', 'F1', 'F2'],
        text='You have pain when you pee, which started yesterday and has stayed the same, with no fever or chills.')]
    return state, summary


def test_reviewed_patient_can_fuse_related_atoms_without_changing_facts_or_sources():
    state, summary = reviewed_patient_example()
    before = deepcopy(summary.facts)
    content = map_summary(state, summary)
    apply_patient_display(state, summary)
    assert len(summary.patient_summary_points) == 1
    assert 'started yesterday' in summary.patient_facing_summary
    assert 'no fever or chills' in summary.patient_facing_summary
    assert summary.facts == before
    policy = summary_display_policy(state, summary, content)
    assert policy['patient_display_mode'] == 'reviewed_groups_with_atomic_fallback'
    assert policy['semantic_grouping']['patient']['accepted_group_count'] == 1
    assert not policy['semantic_grouping']['patient']['fallback_fact_indices']


def test_reviewed_merge_omitting_a_list_item_falls_back_to_complete_atoms():
    state, summary = reviewed_patient_example()
    summary.display_groups[0].text = summary.display_groups[0].text.replace(' or chills', '')
    apply_patient_display(state, summary)
    assert len(summary.patient_summary_points) == 3
    assert 'no fever or chills' in summary.patient_facing_summary
    policy = summary_display_policy(state, summary, map_summary(state, summary))
    assert policy['semantic_grouping']['patient']['rejected_groups'][0]['reason'] == 'patient_content_coverage_mismatch'


def test_reviewed_merge_losing_negation_or_adding_content_is_not_used():
    for change in [lambda t: t.replace('no fever', 'fever'),
                   lambda t: t.replace('pain when', 'severe pain when')]:
        state, summary = reviewed_patient_example()
        summary.display_groups[0].text = change(summary.display_groups[0].text)
        apply_patient_display(state, summary)
        assert len(summary.patient_summary_points) == 3
        assert 'no fever or chills' in summary.patient_facing_summary
        assert 'severe' not in summary.patient_facing_summary


def test_seven_symptom_bullets_is_not_a_hard_cap_or_truncation_rule():
    state, summary = reviewed_patient_example()
    summary.display_groups = []
    summary.facts = [BaselineSummaryFact(category='history_of_present_illness',
        statement='Symptom detail '+str(i)+'.', patient_text='Symptom detail '+str(i)+'.',
        display_id='F'+str(i), source_turn_ids=['P1'], status='reported') for i in range(10)]
    before = deepcopy(summary.facts)
    apply_patient_display(state, summary)
    assert len(summary.patient_summary_points) == 10
    assert all('detail '+str(i)+'.' in summary.patient_facing_summary for i in range(10))
    assert summary.facts == before


def test_patient_group_numeric_guard_compares_the_selected_patient_wording():
    state, summary = reviewed_patient_example()
    # An authorized historical detail may be retained in clinical JSON but not
    # selected for the patient wording. Grouping must preserve the full selected
    # wording, not silently import a date from the physician projection.
    summary.facts[0].statement += ' Documented in 2024.'
    before = deepcopy(summary.facts)
    apply_patient_display(state, summary)
    assert len(summary.patient_summary_points) == 1
    assert '2024' not in summary.patient_facing_summary
    assert summary.facts == before


def test_valid_negatives_do_not_jump_ahead_of_ungrouped_chief_complaint():
    state, summary = reviewed_patient_example()
    summary.display_groups = [SummaryDisplayGroup(audience='patient',
        category='pertinent_negatives', fact_keys=['F2'], text='You have no fever or chills.')]
    apply_patient_display(state, summary)
    assert summary.patient_summary_points[0].endswith('You have pain when you pee.')
    assert summary.patient_summary_points[-1].endswith('You have no fever or chills.')


def test_copula_contractions_do_not_reject_an_otherwise_complete_patient_join():
    from core.app.summary_mapping import _patient_merge_vocabulary
    assert _patient_merge_vocabulary("Your cough is better and it's still there.") == (
        _patient_merge_vocabulary('Your cough is better and still there.'))
    assert _patient_merge_vocabulary("There's no fever.") == _patient_merge_vocabulary('There is no fever.')
    assert _patient_merge_vocabulary("There's no fever.") != _patient_merge_vocabulary('There is fever.')


def background_threads_example(category, rows):
    state, summary = example()
    state['interview_data']['summary_fact_review'] = {'status': 'verified'}
    summary.facts = [BaselineSummaryFact(category=category, statement=text, patient_text=text,
        display_id='F'+str(i), source_turn_ids=['P1'], status='reported',
        patient_merge_key=key, history_element=element)
        for i, (text, key, element) in enumerate(rows)]
    summary.display_groups = [SummaryDisplayGroup(audience='patient', category=category,
        fact_keys=[f.display_id for f in summary.facts],
        text=' '.join(f.patient_text for f in summary.facts))]
    return state, summary


def test_same_medical_history_heading_does_not_link_different_background_threads():
    state, summary = background_threads_example('past_medical_history', [
        ('You had a similar episode last year.', 'previous_episode', None),
        ('You have no known ongoing conditions.', 'baseline_condition_screen', None),
        ('You have not had any operations.', 'surgical_history', None)])
    before = deepcopy(summary.facts)
    apply_patient_display(state, summary)
    assert len(summary.patient_summary_points) == 3
    assert summary.facts == before
    policy = summary_display_policy(state, summary, map_summary(state, summary))
    assert policy['semantic_grouping']['patient']['rejected_groups'][0]['reason'] == 'different_patient_threads'


def test_regular_medicine_and_current_complaint_treatment_are_separate_even_with_bad_shared_key():
    state, summary = background_threads_example('medications', [
        ('You take Medicine A each day.', 'medicine_a', None),
        ('You have taken no medicine for this pain.', 'medicine_a', 'intervention')])
    apply_patient_display(state, summary)
    assert len(summary.patient_summary_points) == 2
    policy = summary_display_policy(state, summary, map_summary(state, summary))
    assert policy['semantic_grouping']['patient']['rejected_groups'][0]['reason'] == 'regular_medicine_mixed_with_current_intervention'


def test_one_specific_medicine_can_keep_name_and_dose_together():
    state, summary = background_threads_example('medications', [
        ('You take Medicine A.', 'regular:medicine_a', None),
        ('You take 5 mg each day.', 'regular:medicine_a', None)])
    before = deepcopy(map_summary(state, summary))
    state['summary_history'] = [dict(content=before)]
    apply_patient_display(state, summary)
    assert len(summary.patient_summary_points) == 1
    assert 'Medicine A' in summary.patient_facing_summary and '5 mg' in summary.patient_facing_summary
    assert map_summary(state, summary) == before


def test_generic_heading_or_missing_thread_is_not_enough_for_reviewed_background_merges():
    for key in [None, 'Medical history', 'past_medical_history', 'background']:
        state, summary = background_threads_example('past_medical_history', [
            ('You had a similar episode last year.', key, None),
            ('You have not had any operations.', key, None)])
        apply_patient_display(state, summary)
        assert len(summary.patient_summary_points) == 2


def test_thread_annotations_do_not_change_public_clinical_facts():
    state, summary = background_threads_example('medications', [
        ('You take Medicine A.', 'regular:medicine_a', None),
        ('You take 5 mg each day.', 'regular:medicine_a', None)])
    before = map_summary(state, summary)
    state['summary_history'] = [dict(content=before)]
    for f in summary.facts:
        f.patient_merge_key = 'another-display-thread'
    assert map_summary(state, summary) == before
