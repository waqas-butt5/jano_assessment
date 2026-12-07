"""Render measurement histories by metric without changing values or provenance."""
from collections import OrderedDict

ALIASES = {
    'systolic_bp': 'bp_systolic', 'diastolic_bp': 'bp_diastolic',
    'oxygen_saturation': 'spo2', 'pulse': 'heart_rate', 'pulse_rate': 'heart_rate',
}
LABELS = {
    'blood_pressure': 'blood pressure', 'bp_systolic': 'systolic blood pressure',
    'bp_diastolic': 'diastolic blood pressure', 'spo2': 'oxygen saturation',
    'heart_rate': 'pulse', 'temperature_c': 'temperature', 'height_cm': 'height',
    'weight_kg': 'weight',
}
UNITS = {'bp_systolic': 'mmHg', 'bp_diastolic': 'mmHg', 'spo2': '%',
         'heart_rate': 'beats/min', 'temperature_c': '°C', 'height_cm': 'cm', 'weight_kg': 'kg'}


def number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and float(value).is_integer():
        return str(int(value))
    return str(value) if value is not None else 'not available'


def is_repeat(item):
    return bool(item.get('repeat_of_measurement_id') or item.get('is_repeat'))


def format_measurements(readings):
    """Keep every reading; only explicit metadata is called a repeat."""
    groups = OrderedDict()
    consumed = set()
    for i, raw in enumerate(readings):
        if i in consumed:
            continue
        item = dict(raw)
        metric = ALIASES.get(item.get('metric'), item.get('metric') or 'measurement')
        value = number(item.get('value'))
        unit = str(item.get('unit') or '').strip()
        if metric in ('bp_systolic', 'bp_diastolic') and item.get('value') is not None:
            opposite = 'bp_diastolic' if metric == 'bp_systolic' else 'bp_systolic'
            for j, other in enumerate(readings):
                if (j == i or j in consumed
                        or ALIASES.get(other.get('metric'), other.get('metric')) != opposite
                        or other.get('value') is None or is_repeat(item) != is_repeat(other)
                        or any(other.get(k) != item.get(k) for k in
                               ('device_id', 'measured_at', 'source', 'unit', 'quality', 'collection_id'))):
                    continue
                a, b = (item['value'], other['value']) if metric == 'bp_systolic' else (other['value'], item['value'])
                metric, value = 'blood_pressure', number(a) + '/' + number(b)
                consumed.add(j)
                break
        suffix = unit if unit == '%' else (' ' + unit if unit else '')
        text = value + suffix
        quality = item.get('quality')
        if quality and quality != 'valid':
            text += ' (quality ' + str(quality).replace('_', ' ') + ')'
        groups.setdefault(metric, []).append((text, is_repeat(item)))
    output = []
    for metric, entries in groups.items():
        label = LABELS.get(metric, str(metric).replace('_', ' '))
        if len(entries) == 1:
            text, repeat = entries[0]
            output.append(label + ' ' + text + (' (repeat reading)' if repeat else ''))
            continue
        repeat_count = sum(repeat for _, repeat in entries)
        initial_count = len(entries) - repeat_count
        parts = []
        n_repeat = n_initial = 0
        for text, repeat in entries:
            if repeat:
                n_repeat += 1
                qualifier = 'repeat' if repeat_count == 1 else 'repeat ' + str(n_repeat)
            else:
                n_initial += 1
                qualifier = 'initial' if initial_count == 1 and repeat_count else 'reading ' + str(n_initial)
            parts.append(qualifier + ' ' + text)
        output.append(label + ': ' + ', '.join(parts))
    return '; '.join(output)


def readings_from_turns(turns):
    """Adapt transcript readings; absence of a repeat link stays unspecified."""
    readings = []
    for turn in turns:
        repeat_ids = turn.get('repeat_of_measurement_ids') or {}
        ids = turn.get('measurement_ids') or {}
        for metric, value in (turn.get('measurements') or {}).items():
            canonical = ALIASES.get(metric, metric)
            if metric == 'capture_status':
                canonical = {'stethoscope': 'stethoscope_capture_status',
                             'otoscope': 'otoscope_capture_status'}.get(turn.get('device'), metric)
            readings.append(dict(
                metric=canonical, value=value, unit=UNITS.get(canonical, ''),
                measured_at=turn.get('measured_at'), device_id=turn.get('device'),
                source='device', collection_id=turn.get('turn_id'),
                measurement_id=ids.get(metric), repeat_of_measurement_id=repeat_ids.get(metric),
                is_repeat=bool(turn.get('is_repeat') or turn.get('repeat_of_turn_id')
                               or metric in (turn.get('repeat_metrics') or [])),
                quality=turn.get('quality_status')))
    return readings


MEASUREMENT_POINT_PREFIX = 'Your recorded measurements were: '


def replace_measurement_points(points, measurement_text):
    """Replace only application-generated measurement bullets, never other facts."""
    result = []
    replaced = False
    for point in points:
        heading = 'Measurements: ' if point.startswith('Measurements: ') else ''
        if point.removeprefix(heading).startswith(MEASUREMENT_POINT_PREFIX):
            if not replaced:
                result.append(heading + MEASUREMENT_POINT_PREFIX + measurement_text + '.')
                replaced = True
        else:
            result.append(point)
    return result, replaced
