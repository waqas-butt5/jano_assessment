"""Measurement formatting must group repeats without inventing repeat provenance."""
from copy import deepcopy

from core.interview.measurement_display import format_measurements, readings_from_turns
from core.interview.baseline_interview import (BaselineInterviewEngine, BaselineSession,
    BaselineSummaryOutput, BaselineClinicianSummary, PhysicianSummarySection)


def reading(metric, value, unit, repeat=None, at='time-1'):
    return dict(metric=metric, value=value, unit=unit, measured_at=at, device_id='device',
                source='device', quality='valid', repeat_of_measurement_id=repeat)


def test_original_example_groups_pulse_with_repeat_before_other_metrics():
    values = [reading('height_cm', 162.0, 'cm'), reading('bp_systolic', 128.0, 'mmHg'),
              reading('bp_diastolic', 76.0, 'mmHg'), reading('spo2', 99.0, '%'),
              reading('heart_rate', 112.0, 'beats/min'), reading('temperature_c', 36.8, '°C'),
              reading('weight_kg', 52.0, 'kg'), reading('heart_rate', 110.0, 'beats/min', repeat='pulse-1', at='time-2')]
    before = deepcopy(values)
    text = format_measurements(values)
    assert 'pulse: initial 112 beats/min, repeat 110 beats/min; temperature 36.8 °C' in text
    assert text.endswith('weight 52 kg')
    assert 'blood pressure 128/76 mmHg' in text
    assert text.count('pulse') == 1
    assert values == before


def test_multiple_and_identical_repeats_are_not_dropped_or_averaged():
    text = format_measurements([reading('heart_rate', 112, 'beats/min'),
        reading('pulse_rate', 112, 'beats/min', repeat='p1'),
        reading('pulse', 110, 'beats/min', repeat='p2')])
    assert text == 'pulse: initial 112 beats/min, repeat 1 112 beats/min, repeat 2 110 beats/min'


def test_two_unlinked_readings_are_not_asserted_to_be_repeat():
    text = format_measurements([reading('heart_rate', 112, 'beats/min'), reading('heart_rate', 110, 'beats/min')])
    assert text == 'pulse: reading 1 112 beats/min, reading 2 110 beats/min'


def test_bp_initial_and_repeat_pairs_stay_separate_and_units_are_preserved():
    text = format_measurements([reading('bp_systolic', 150, 'mmHg'), reading('bp_diastolic', 95, 'mmHg'),
        reading('bp_systolic', 145, 'mmHg', repeat='bp1', at='time-2'),
        reading('bp_diastolic', 90, 'mmHg', repeat='bp2', at='time-2')])
    assert text == 'blood pressure: initial 150/95 mmHg, repeat 145/90 mmHg'
    mixed = format_measurements([reading('temperature_c', 37, '°C'), reading('temperature_c', 98.6, '°F', repeat='t1')])
    assert '37 °C' in mixed and '98.6 °F' in mixed


def test_partial_repeat_does_not_label_other_same_device_metric_a_repeat():
    turns = [dict(turn_id='M1', device='pulse_oximeter', measurements={'oxygen_saturation': 99, 'pulse_rate': 112}),
             dict(turn_id='M2', device='pulse_oximeter', measurements={'oxygen_saturation': 99, 'pulse_rate': 110},
                  repeat_of_measurement_ids={'pulse_rate': 'pulse-1'})]
    text = format_measurements(readings_from_turns(turns))
    assert 'oxygen saturation: reading 1 99%, reading 2 99%' in text
    assert 'pulse: initial 112 beats/min, repeat 110 beats/min' in text


def test_local_summary_repair_replaces_existing_measurement_bullet_without_changing_facts():
    session = BaselineSession(transcript=[
        dict(turn_id='M1', speaker='device', device='pulse_oximeter', measurements={'pulse_rate': 112}),
        dict(turn_id='M2', speaker='device', device='thermometer', measurements={'temperature_c': 36.8}),
        dict(turn_id='M3', speaker='device', device='pulse_oximeter', measurements={'pulse_rate': 110}, repeat_of_turn_id='M1')])
    output = BaselineSummaryOutput(clinician_summary=BaselineClinicianSummary(
        chief_concern='Concern', concise_narrative='Patient reports concern.',
        patient_summary_points=['You reported a concern.', 'Your recorded measurements were: pulse 112; temperature 36.8; pulse 110.'],
        physician_summary_sections=[PhysicianSummarySection(heading='Objective', points=['pulse 112 beats/min', 'temperature 36.8 °C', 'pulse 110 beats/min'])]))
    before = deepcopy(session.transcript)
    repaired = BaselineInterviewEngine._repair_summary_quality_locally(output, session)
    points = repaired.clinician_summary.patient_summary_points
    assert sum(p.startswith('Your recorded measurements were:') for p in points) == 1
    assert 'pulse: initial 112 beats/min, repeat 110 beats/min; temperature 36.8 °C.' in ' '.join(points)
    objective = next(s for s in repaired.clinician_summary.physician_summary_sections if s.heading == 'Objective')
    assert 'pulse: initial 112 beats/min, repeat 110 beats/min' in ' '.join(objective.points)
    assert session.transcript == before
