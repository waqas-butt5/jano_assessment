"""Patient summary presentation must preserve facts and visible list boundaries."""
import pytest
from core.app.patient_messages import summary_review_text, SUMMARY_CHECK_REQUEST


def test_patient_review_preserves_bullets_numbers_and_final_confirmation():
    result = summary_review_text('- Concern: Palpitations.\n- Weight: 52.0 kg.\n- Pulse: initial 112, repeat 110 beats/min.')
    assert result == ('- Concern: Palpitations.\n\n- Weight: 52.0 kg.\n\n'
                      '- Pulse: initial 112, repeat 110 beats/min.\n\n' + SUMMARY_CHECK_REQUEST)
    assert summary_review_text(result) == result


def test_legacy_unbulleted_lines_stay_separate_without_changing_the_words():
    result = summary_review_text('You have a cough.\nYou are unsure when it started.\n\nTemperature 36.8 °C')
    assert result == ('You have a cough.\n\nYou are unsure when it started.\n\n'
                      'Temperature 36.8 °C.\n\n' + SUMMARY_CHECK_REQUEST)


def test_empty_summary_does_not_invent_a_fact():
    assert summary_review_text('') == SUMMARY_CHECK_REQUEST


def test_legacy_topic_labels_are_normalized_but_uncertainty_and_record_provenance_remain():
    text=summary_review_text('- Current concern: You reported cough.\n'
        '- Family history (from your existing record): A relative had a thyroid condition.\n'
        '- Health and surgery history: Unclear: Operation details unknown.')
    assert text.startswith('- Symptoms: You reported cough.')
    assert 'Current concern:' not in text and '- Family history:' in text
    assert '- Medical history: Unclear:' in text
    assert 'Your existing record notes: A relative had a thyroid condition.' in text
    assert 'Unclear: Operation details unknown.' in text


@pytest.mark.parametrize('original,expected',[
    ('Your record notes you do not smoke, enjoy walking around your neighborhood, and have construction-dust exposure.',
     'You do not smoke, enjoy walking around your neighborhood, and have construction-dust exposure.'),
    ('Your record shows that you take Med A 5 mg.','You take Med A 5 mg.'),
    ('The medical record indicates no known medicine allergies.','No known medicine allergies.'),
    ('Your existing record notes: Your record shows you do not smoke.','You do not smoke.'),
    ('Your record notes you do not smoke. Your record shows you walk daily.',
     'You do not smoke. You walk daily.'),
    ('Your record notes your father had a stroke at 60.','Your father had a stroke at 60.'),
    ('Your record notes mU dose; MU dose also recorded.','mU dose; MU dose also recorded.'),
    ('Your record from 2024 notes you did not smoke.','Your record from 2024 notes you did not smoke.'),
    ('Your record incorrectly states you smoke.','Your record incorrectly states you smoke.'),
    ('Your record does not show the dose.','Your record does not show the dose.'),
])
def test_record_clause_drops_only_simple_duplicate_attribution(original,expected):
    from core.interview.summary_presentation import record_patient_clause_text
    assert record_patient_clause_text(original)==expected
