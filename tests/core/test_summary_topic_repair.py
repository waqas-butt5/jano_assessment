"""Readable topic grouping must never hide later verified facts."""
from copy import deepcopy

from core.app.summary_mapping import repair_summary_mapping, map_summary, _measurement_summary
from core.interview.baseline_interview import BaselineClinicianSummary, BaselineSummaryFact, PhysicianSummarySection


def fixture():
    state = dict(summary_history=[], interview_data=dict(evidence={
        'P1': [dict(kind='patient_message', source_id='message-1', occurred_at=None,
                    field_path=None, record_table=None, version=None)]}, safety_flags=[]),
        measurements=[], safety=dict(level=None, alert_id=None, requires_immediate_action=False, rationale=None),
        audit=[], context=dict(consent_recording=False))
    facts = [BaselineSummaryFact(category='history_of_present_illness',
        statement=f'Patient reports symptom detail {i} (P1).', status='reported', source_turn_ids=['P1'])
        for i in range(1, 15)]
    facts += [
        BaselineSummaryFact(category='medications', statement='Paracetamol 5 ml once last night; helped a little.',
                            status='reported', source_turn_ids=['P1']),
        BaselineSummaryFact(category='allergies', statement='No known medication allergies.',
                            status='denied', source_turn_ids=['P1']),
        BaselineSummaryFact(category='family_history', statement='Father has a history of kidney stones.',
                            status='reported', source_turn_ids=['P1']),
    ]
    summary = BaselineClinicianSummary(patient_summary_points=['Temporary summary.'],
        chief_concern='Concern', concise_narrative='Details.', facts=facts,
        physician_summary_sections=[PhysicianSummarySection(heading='Consultation context', points=['Visit.'])])
    return state, summary


def test_repair_retains_late_facts_and_groups_them_without_changing_provenance():
    state, summary = fixture()
    original = deepcopy(summary.model_dump())
    repaired, _ = repair_summary_mapping(state, summary)
    text = repaired.patient_facing_summary
    assert 'Paracetamol 5 ml once last night' in text
    assert 'No known medication allergies' in text
    assert 'kidney stones' in text
    assert 'Medications:' in text and 'Allergies:' in text and 'Family history:' in text
    assert 'You reported:' not in text and 'Patient reports' not in text and '(P1)' not in text
    for i in range(1, 15):
        assert f'symptom detail {i}' in text.lower()
    assert len(repaired.patient_summary_points) < len(repaired.facts)
    assert repaired.model_dump()['facts'] == original['facts']
    assert summary.model_dump() == original
    mapped = map_summary(state, repaired)
    assert len(mapped['facts']) == len(repaired.facts)
    assert '(P1)' not in str(mapped['subjective'])
    assert all(f['source_refs'][0]['source_id'] == 'message-1' for f in mapped['facts'])


def test_no_fixed_bullet_cap_and_qualifiers_or_record_status_are_not_erased():
    state, summary = fixture()
    summary.facts = [BaselineSummaryFact(category='history_of_present_illness',
        statement=f'Detail {i}: ' + 'long supported description ' * 25,
        status='reported', source_turn_ids=['P1']) for i in range(12)]
    summary.facts += [
        BaselineSummaryFact(category='medications', statement='Medicine use has not been confirmed.',
                            status='uncertain', source_turn_ids=['P1']),
        BaselineSummaryFact(category='medications', statement='Previous prescription was 5 mg daily.',
                            status='record_supplied', source_turn_ids=['P1']),
        BaselineSummaryFact(category='medications', statement='Dose was reported differently on two occasions.',
                            status='conflicting', source_turn_ids=['P1']),
    ]
    repaired, _ = repair_summary_mapping(state, summary)
    assert len(repaired.patient_summary_points) > 9
    assert 'Detail 11:' in repaired.patient_facing_summary
    assert 'Unclear:' in repaired.patient_facing_summary
    assert 'Conflicting reports:' in repaired.patient_facing_summary
    assert 'Your existing record notes:' in repaired.patient_facing_summary


def test_measurement_display_pairs_bp_and_keeps_repeat_readings_separate():
    def reading(metric, value, unit, timestamp='2026-11-30T01:00:00Z', repeat=None):
        return dict(metric=metric, value=value, unit=unit, measured_at=timestamp,
                    device_id='device', source='device', quality='valid', repeat_of_measurement_id=repeat)
    state = dict(measurements=[reading('bp_systolic', 112.0, 'mmHg'), reading('bp_diastolic', 74.0, 'mmHg'),
        reading('spo2', 99.0, '%'), reading('heart_rate', 80.0, 'beats/min'),
        reading('temperature_c', 36.7, '°C'), reading('height_cm', 158.0, 'cm'), reading('weight_kg', 54.5, 'kg'),
        reading('heart_rate', 78.0, 'beats/min', timestamp='2026-11-30T01:05:00Z', repeat='old-pulse')])
    before = deepcopy(state)
    text = _measurement_summary(state)
    assert 'blood pressure 112/74 mmHg' in text and 'oxygen saturation 99%' in text
    assert 'temperature 36.7 °C' in text and 'height 158 cm' in text and 'weight 54.5 kg' in text
    assert 'pulse: initial 80 beats/min, repeat 78 beats/min' in text
    assert 'bp systolic' not in text and 'temperature c' not in text
    assert state == before


def test_bp_pair_never_combines_values_from_different_measurement_times():
    text = _measurement_summary(dict(measurements=[
        dict(metric='bp_systolic', value=120, unit='mmHg', measured_at='time-1'),
        dict(metric='bp_diastolic', value=70, unit='mmHg', measured_at='time-2')]))
    assert '120/70' not in text
    assert 'systolic blood pressure 120 mmHg' in text
    assert 'diastolic blood pressure 70 mmHg' in text
