"""Source-bound negative-belief projection and narrow patient display merging."""
from copy import deepcopy

import pytest

from core.app.summary_review import SummaryEvidenceReview, normalize_review, validate_review
from core.interview.baseline_interview import BaselineSummaryFact
from core.interview.llm import load_prompt


def belief_review(quote="I take them so I don't think I'm pregnant."):
    text = "These are my birth control pills. " + quote
    facts = [
        BaselineSummaryFact(category="medications", display_id="M", status="reported",
            statement="Takes birth control pills.", patient_text="You take birth control pills.",
            source_turn_ids=["P1"]),
        BaselineSummaryFact(category="ob_history", display_id="B", status="reported",
            statement="Takes pills because they do not think they are pregnant.",
            patient_text="You don't think you're pregnant, which is why you take the pills.",
            source_turn_ids=["P1"]),
    ]
    review = SummaryEvidenceReview(facts=facts, turn_reviews=[dict(turn_id="P1", clauses=[
        dict(quote="These are my birth control pills.", disposition="represented",
            fact_keys=["M"], category="medications", information_state="known"),
        dict(quote=quote, disposition="represented", fact_keys=["B"],
            category="ob_history", information_state="known"),
    ])], draft_fact_reviews=[], profile_reviews=[
        dict(field=k, outcome="unchanged", value=None, fact_keys=[])
        for k in ["age", "sex", "pregnancy_status"]],
        display_groups=[], remaining_gaps=[], safety_flags=[])
    turns = [dict(turn_id="P1", speaker="patient", text=text)]
    evidence = {"P1": [dict(kind="patient_message", source_id="answer-1")]}
    context = {"patient": {"sex": "F", "pregnancy_status": "prefer_not_to_say"}}
    return review, turns, evidence, context


@pytest.mark.parametrize("quote", [
    "I take them so I don't think I'm pregnant.",
    "— I take them so I don't think I'm pregnant.",
    "I don't think I'm pregnant.",
    "I do not think I am pregnant.",
    "so I don't think I'm pregnant. ",
])
def test_literal_belief_is_not_reversed_into_drug_purpose(quote):
    review, turns, evidence, context = belief_review(quote)
    before = deepcopy(review)
    fixed, notes = normalize_review(review, [], evidence, context, turns=turns)
    assert fixed.facts[1].statement == "Does not think they are pregnant."
    assert fixed.facts[1].patient_text == "You don't think you're pregnant."
    assert fixed.facts[1].status == before.facts[1].status
    assert fixed.facts[1].source_turn_ids == ["P1"]
    assert fixed.facts[0] == before.facts[0]
    assert context["patient"]["pregnancy_status"] == "prefer_not_to_say"
    assert not validate_review(fixed, turns, [], evidence, context)
    assert any(n["kind"] == "literal_qualified_belief_display_projection"
               and n["original"]["statement"] == before.facts[1].statement for n in notes)
    assert review == before


@pytest.mark.parametrize("quote", [
    "I don't think I'm pregnant, but I had a positive test.",
    "My last period was in May and I don't think I'm pregnant.",
    "I don't think I am pregnant because I had a negative test.",
    "I don't think I'm pregnant and I would like a test.",
])
def test_mixed_reproductive_source_is_not_shortened_by_belief_projection(quote):
    review, turns, evidence, context = belief_review(quote)
    fixed, notes = normalize_review(review, [], evidence, context, turns=turns)
    assert fixed.facts[1] == review.facts[1]
    assert not any(n["kind"] == "literal_qualified_belief_display_projection" for n in notes)


def test_no_medication_fact_or_already_simple_belief_is_not_rewritten():
    review, turns, evidence, context = belief_review()
    review.facts.pop(0)
    fixed, notes = normalize_review(review, [], evidence, context, turns=turns)
    assert fixed.facts[0] == review.facts[0]
    review, turns, evidence, context = belief_review()
    review.facts[1].statement = "Does not think they are pregnant."
    review.facts[1].patient_text = "You don't think you're pregnant."
    fixed, notes = normalize_review(review, [], evidence, context, turns=turns)
    assert fixed.facts == review.facts
    assert not any(n["kind"] == "literal_qualified_belief_display_projection" for n in notes)


def test_third_party_attribution_is_never_reassigned_to_the_patient():
    review, turns, evidence, context = belief_review()
    review.facts[1].statement = "Mother takes pills because she does not think she is pregnant."
    fixed, notes = normalize_review(review, [], evidence, context, turns=turns)
    assert fixed.facts[1] == review.facts[1]
    assert not any(n["kind"] == "literal_qualified_belief_display_projection" for n in notes)


def test_patient_merge_prompt_is_narrow_and_preserves_every_key():
    prompt = load_prompt("patient_summary_merge.txt")
    assert "DISPLAY-ONLY task" in prompt
    assert "every supplied key exactly once" in prompt
    assert "repeated meaning once" in prompt
    assert "never inverted or broadened" in prompt


def test_calendar_year_is_not_rewritten_as_elapsed_one_year():
    from core.app.summary_review import SourceClause
    review, turns, evidence, context = belief_review()
    turns[0]['text'] += ' I had this last year, around June.'
    review.facts.append(BaselineSummaryFact(category='past_medical_history', display_id='Y',
        source_turn_ids=['P1'], status='reported',
        statement='Similar episode about one year ago, around June.',
        patient_text='You had it one year ago, around June.'))
    review.turn_reviews[0].clauses.append(SourceClause(quote='I had this last year, around June.',
        disposition='represented', fact_keys=['Y'], category='past_medical_history', information_state='known'))
    fixed, notes = normalize_review(review, [], evidence, context, turns=turns)
    assert fixed.facts[-1].statement == 'Similar episode last year, around June.'
    assert fixed.facts[-1].patient_text == 'You had it last year, around June.'
    assert any(n['kind'] == 'literal_calendar_reference_restored' for n in notes)
    review.turn_reviews[0].clauses.pop()
    fixed, notes = normalize_review(review, [], evidence, context, turns=turns)
    assert fixed.facts[-1] == review.facts[-1]  # Do not borrow another unit's calendar.


def test_unknown_medicine_frequency_does_not_invent_dose_memory_loss():
    from test_summary_evidence_review import scene, review_errors
    from core.app.summary_review import SourceClause
    state, session, output, review = scene()
    session.transcript[1]['text'] = "I take Med A. I'm not sure how often. I drink tea."
    review.turn_reviews[1].clauses.insert(1, SourceClause(quote="I'm not sure how often.",
        disposition='represented', fact_keys=['F3'], category='medications', information_state='uncertain'))
    review.facts[2].statement = 'Takes Med A; dose and frequency unrecalled.'
    review.facts[2].patient_text = "You take Med A; you are not sure how often."
    assert any('unrecalled dose/strength' in e for e in review_errors(state, session, output, review))
    review.facts[2].statement = 'Takes Med A; frequency unrecalled.'
    assert not review_errors(state, session, output, review)


def test_mixed_explicit_and_qualified_source_does_not_qualify_the_wrong_fact():
    from test_summary_evidence_review import scene, review_errors
    from core.app.summary_review import SourceClause
    state, session, output, review = scene()
    session.transcript[1]['text'] = "I take Med A, but I don't think I take it daily. I drink tea."
    review.turn_reviews[1].clauses[0].quote = "I take Med A, but I don't think I take it daily."
    review.facts[2].statement = "Takes Med A."
    review.facts.append(BaselineSummaryFact(category='medications', display_id='F9',
        source_turn_ids=['P2'], status='reported',
        statement='Does not think they take it daily.',
        patient_text="You don't think you take it daily."))
    review.turn_reviews[1].clauses[0].fact_keys.append('F9')
    errors = review_errors(state, session, output, review)
    assert any('split the quoted source unit' in e for e in errors)
    assert not any(e.startswith('F3: preserve the source negative-belief') for e in errors)
    review.turn_reviews[1].clauses[0] = SourceClause(quote='I take Med A, but ',
        disposition='represented', fact_keys=['F3'], category='medications', information_state='known')
    review.turn_reviews[1].clauses.insert(1, SourceClause(quote="I don't think I take it daily.",
        disposition='represented', fact_keys=['F9'], category='medications', information_state='known'))
    assert not review_errors(state, session, output, review)


def test_equivalent_urinary_output_wording_is_not_an_inferred_dehydration_diagnosis():
    from test_summary_evidence_review import scene, review_errors
    from core.interview.baseline_interview import BaselineFactStatus
    state, session, output, review = scene()
    text = "I don't know whether the amount of urine is less than usual."
    session.transcript[0]['text'] = text + ' I can sleep normally.'
    review.turn_reviews[0].clauses[0].quote = text
    review.turn_reviews[0].clauses[0].information_state = 'uncertain'
    review.facts[0].status = BaselineFactStatus.UNCERTAIN
    review.facts[0].display_role = 'important_gap'
    review.facts[0].patient_text = None
    review.facts[0].statement = 'Amount of urine passed compared with usual is unknown.'
    assert not review_errors(state, session, output, review)
    review.facts[0].statement += ' Relevant for assessing dehydration.'
    assert any('explicit unknown proposition adds content' in e
               for e in review_errors(state, session, output, review))


def test_repeat_corroboration_repairs_only_a_literal_same_polarity_subclaim_citation():
    from core.app.summary_review import SourceClause
    review, turns, evidence, context = belief_review()
    review.facts.append(BaselineSummaryFact(category='pertinent_negatives', display_id='N',
        source_turn_ids=['P1'], status='reported', statement='Denies vomiting and blood in urine.',
        patient_text="You haven't been vomiting and haven't seen blood in your urine."))
    turns.append(dict(turn_id='P2', speaker='patient', text="I haven't been vomiting."))
    evidence['P2'] = [dict(kind='patient_message')]
    review.turn_reviews.append(dict(turn_id='P2', clauses=[]))
    from core.app.summary_review import TurnReview
    review.turn_reviews[-1] = TurnReview(turn_id='P2', clauses=[SourceClause(
        quote="I haven't been vomiting.", disposition='represented', fact_keys=['N'],
        category='pertinent_negatives', information_state='known')])
    fixed, notes = normalize_review(review, [], evidence, context, turns=turns)
    assert fixed.facts[-1].source_turn_ids == ['P1','P2']
    assert fixed.facts[-1].statement == review.facts[-1].statement
    assert any(n['kind'] == 'corroborating_source_citation_restored' for n in notes)
    turns[-1]['text'] = 'I have been vomiting.'
    review.turn_reviews[-1].clauses[0].quote = turns[-1]['text']
    fixed, _ = normalize_review(review, [], evidence, context, turns=turns)
    assert fixed.facts[-1].source_turn_ids == ['P1']


def test_denied_blood_does_not_imply_denied_black_stool():
    from test_summary_evidence_review import scene, review_errors
    state, session, output, review = scene()
    session.transcript[0]['text'] = "No blood in the stool. I can sleep normally."
    review.turn_reviews[0].clauses[0].quote = 'No blood in the stool.'
    review.turn_reviews[0].clauses[0].category = 'pertinent_negatives'
    review.facts[0].category = 'pertinent_negatives'
    review.facts[0].statement = 'Denies blood or black color in the stool.'
    review.facts[0].patient_text = 'You have no blood in the stool.'
    assert any('named negative appearance "black"' in e for e in review_errors(state, session, output, review))
    review.facts[0].statement = 'Denies blood in the stool.'
    assert not review_errors(state, session, output, review)


@pytest.mark.parametrize('text', ['Takes ', 'Has taken no medicine for current pain.'])
def test_physician_group_cannot_claim_medication_coverage_while_dropping_drug_name(text):
    from core.app.summary_mapping import semantic_display_groups
    from core.interview.baseline_interview import SummaryDisplayGroup
    from test_semantic_summary_groups import example
    state, summary = example()
    summary.facts = [BaselineSummaryFact(category='medications', display_id='A',
        statement='Takes "Trust pills", birth control pills.', patient_text='You take Trust pills.',
        source_turn_ids=['P1'], status='reported'),
        BaselineSummaryFact(category='medications', display_id='B',
        statement='Has taken no medicine for current pain.', patient_text='You have taken no medicine for pain.',
        source_turn_ids=['P1'], status='reported')]
    summary.display_groups = [SummaryDisplayGroup(audience='physician', category='medications',
        fact_keys=['A','B'], text=text)]
    groups, audit = semantic_display_groups(summary, 'physician', strict_vocabulary=True)
    assert not groups and audit['fallback_fact_indices'] == [0,1]
    assert audit['rejected_groups'][0]['reason'] == 'physician_fact_content_coverage_mismatch'


def test_targeted_source_patch_recovers_without_reextracting_good_facts():
    from types import SimpleNamespace
    from test_summary_evidence_review import scene
    from core.app.summary_review import SummaryEvidencePatch, review_summary
    state, session, output, good = scene()
    bad = good.model_copy(deep=True)
    bad.turn_reviews[1].clauses[1].fact_keys = ['F3']
    class PatchingLLM:
        def __init__(self):
            self.calls = []
        def generate_structured(self, **kwargs):
            self.calls.append(kwargs)
            if kwargs['response_model'] is SummaryEvidencePatch:
                return SummaryEvidencePatch(turn_reviews=[good.turn_reviews[1]])
            return bad.model_copy(deep=True)
    llm = PatchingLLM()
    result = review_summary(SimpleNamespace(llm=llm), session, state, output)
    assert state['interview_data']['summary_fact_review']['status'] == 'verified'
    assert [f.statement for f in result.clinician_summary.facts] == [f.statement for f in good.facts]
    assert any(c['response_model'] is SummaryEvidencePatch for c in llm.calls)
    assert state['interview_data']['summary_fact_review']['attempts'][-1]['mode'] == 'targeted_source_patch'


@pytest.mark.parametrize('repair_second', [True, False])
def test_targeted_patch_rechecks_new_errors_and_is_bounded(repair_second):
    from types import SimpleNamespace
    from test_summary_evidence_review import scene
    from core.app.summary_review import SummaryEvidencePatch, review_summary
    state, session, output, good = scene()
    bad = good.model_copy(deep=True)
    bad.turn_reviews[1].clauses[1].fact_keys = ['F3']
    class PatchingLLM:
        def __init__(self):
            self.patches = 0
        def generate_structured(self, **kwargs):
            if kwargs['response_model'] is SummaryEvidencePatch:
                self.patches += 1
                return SummaryEvidencePatch(turn_reviews=[good.turn_reviews[1]]) if (
                    repair_second and self.patches == 2) else SummaryEvidencePatch()
            return bad.model_copy(deep=True)
    llm = PatchingLLM()
    result = review_summary(SimpleNamespace(llm=llm), session, state, output)
    audit = state['interview_data']['summary_fact_review']
    assert llm.patches == 2
    assert audit['status'] == ('verified' if repair_second else 'unverified')
    assert len([a for a in audit['attempts'] if a.get('mode') == 'targeted_source_patch']) == 2
    if not repair_second:
        assert result.review_required


@pytest.mark.parametrize('different_source,different_date', [(False, False), (True, False), (False, True)])
def test_same_source_onset_views_merge_without_dropping_a_different_date(different_source, different_date):
    from core.app.summary_mapping import semantic_display_groups
    from core.interview.baseline_interview import SummaryDisplayGroup
    from test_semantic_summary_groups import example
    state, summary = example()
    summary.facts = [
        BaselineSummaryFact(category='chief_complaint', display_id='A', source_turn_ids=['P1','P3'],
            status='reported', history_element='onset', statement='Pain first noticed yesterday.',
            patient_text='Your pee hurts, and you first noticed it yesterday.'),
        BaselineSummaryFact(category='history_of_present_illness', display_id='B',
            source_turn_ids=['P2' if different_source else 'P3'], status='reported', history_element='onset',
            statement='The pain started yesterday.', patient_text='The pain started ' + ('Monday.' if different_date else 'yesterday.')),
    ]
    summary.display_groups = [SummaryDisplayGroup(audience='patient', category='chief_complaint',
        fact_keys=['A','B'], text='Your pee hurts, and you first noticed the pain yesterday.')]
    groups, audit = semantic_display_groups(summary, 'patient', strict_vocabulary=True)
    assert bool(groups) == (not different_source and not different_date)
    if different_date:
        assert 'monday' in audit['rejected_groups'][0]['missing_content_words']


def test_ordinary_background_unknowns_are_hidden_even_with_an_overbroad_model_safety_tag():
    from core.app.summary_mapping import apply_patient_display
    from test_semantic_summary_groups import example
    state, summary = example()
    summary.facts.append(BaselineSummaryFact(category='medications', display_id='U',
        source_turn_ids=['P1'], status='uncertain', display_role='safety_gap',
        statement='Current medicine use unknown.', patient_text='You do not remember which medicines you take.'))
    before = deepcopy(summary.facts)
    apply_patient_display(state, summary)
    assert 'do not remember' not in summary.patient_facing_summary
    summary.safety_flags = ['Current medicine use unknown.']
    apply_patient_display(state, summary)
    assert 'do not remember' in summary.patient_facing_summary
    assert summary.facts == before


@pytest.mark.parametrize('text,clinical', [
    ('Dysuria since yesterday, the main current concerns.', 'Dysuria since yesterday.'),
    ('Dysuria since yesterday; with frequent urination, these are her main concerns.',
     'Dysuria since yesterday; with frequent urination.'),
    ('The patient identifies burning urination as her main current symptoms.', 'burning urination.'),
    ('Dysuria since yesterday; these are her main concerns because it affects work.',
     'Dysuria since yesterday; these are her main concerns because it affects work.'),
    ('Dysuria since yesterday; frequent urination is a main accompanying concern.',
     'Dysuria since yesterday; frequent urination.'),
])
def test_physician_meta_filler_removed_without_cutting_clinical_content(text, clinical):
    from core.app.physician_summary import _clean_statement
    assert _clean_statement(text, {}) == clinical


def test_patient_frequency_paraphrase_keeps_quantity_polarity_and_time():
    from core.app.summary_mapping import _patient_merge_vocabulary
    assert _patient_merge_vocabulary('It burns whenever you pee.') == _patient_merge_vocabulary('Burning every time you pee.')
    assert _patient_merge_vocabulary('Not every time you pee.') != _patient_merge_vocabulary('Every time you pee.')


def test_registration_is_not_repeated_as_additional_existing_history():
    from core.app.physician_summary import _additional_record_lines
    content = {'facts': [dict(fact_id='profile', value='Age 26 years', status='record_supplied',
        source_refs=[dict(kind='record', record_table='patients', source_id='p1')]) ]}
    assert _additional_record_lines(content, {'current_summary_fact_ids': ['profile']}, set(), [], {}) == []
