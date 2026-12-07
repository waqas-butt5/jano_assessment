"""HTTP representations of every device supported by the original interview engine."""

DEVICE_METRICS = {
    'blood_pressure_monitor': ['bp_systolic', 'bp_diastolic'],
    'pulse_oximeter': ['spo2', 'heart_rate'],
    'thermometer': ['temperature_c'],
    'stadiometer': ['height_cm'],
    'weighing_scale': ['weight_kg'],
    'stethoscope': ['stethoscope_capture_status'],
    'spirometer': ['spirometry'],
    'otoscope': ['otoscope_capture_status'],
}
REQUIRED_BASELINE_METRICS = (
    'bp_systolic', 'bp_diastolic', 'spo2', 'heart_rate',
    'temperature_c', 'height_cm', 'weight_kg',
)
METRIC_DEVICE = {metric: device for device, metrics in DEVICE_METRICS.items() for metric in metrics}
# Legacy physician/staff text remains recordable but cannot drive clinical escalation.
METRIC_DEVICE.update(stethoscope_finding='stethoscope', otoscope_finding='otoscope')
METRIC_UNITS = {'bp_systolic': 'mmHg', 'bp_diastolic': 'mmHg', 'heart_rate': 'beats/min',
                'temperature_c': '°C', 'spo2': '%', 'height_cm': 'cm', 'weight_kg': 'kg',
                'stethoscope_finding': 'text', 'stethoscope_capture_status': 'text',
                'spirometry': 'text', 'otoscope_capture_status': 'text', 'otoscope_finding': 'text'}
TEXT_METRICS = {'stethoscope_finding', 'stethoscope_capture_status', 'spirometry', 'otoscope_capture_status', 'otoscope_finding'}
RULE_METRICS = {'bp_systolic': 'systolic_bp', 'bp_diastolic': 'diastolic_bp',
                'heart_rate': 'pulse_rate', 'spo2': 'oxygen_saturation',
                'temperature_c': 'temperature_c', 'height_cm': 'height_cm', 'weight_kg': 'weight_kg',
                'stethoscope_finding': 'auscultation',
                'stethoscope_capture_status': 'capture_status',
                'spirometry': 'spirometry',
                'otoscope_capture_status': 'capture_status', 'otoscope_finding': 'otoscopy'}
