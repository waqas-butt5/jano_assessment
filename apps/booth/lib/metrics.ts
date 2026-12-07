export const METRICS = [
  { id: 'bp_systolic', unit: 'mmHg', label: 'BP systolic', numeric: true },
  { id: 'bp_diastolic', unit: 'mmHg', label: 'BP diastolic', numeric: true },
  { id: 'spo2', unit: '%', label: 'Oxygen saturation', numeric: true },
  { id: 'heart_rate', unit: 'beats/min', label: 'Pulse', numeric: true },
  { id: 'temperature_c', unit: '°C', label: 'Temperature', numeric: true },
  { id: 'height_cm', unit: 'cm', label: 'Height', numeric: true },
  { id: 'weight_kg', unit: 'kg', label: 'Weight', numeric: true },
  { id: 'stethoscope_finding', unit: 'text', label: 'Stethoscope finding', numeric: false },
  { id: 'stethoscope_capture_status', unit: 'text', label: 'Stethoscope recording status', numeric: false },
  { id: 'spirometry', unit: 'text', label: 'Spirometry report', numeric: false },
  { id: 'otoscope_capture_status', unit: 'text', label: 'Otoscope capture status', numeric: false },
  { id: 'otoscope_finding', unit: 'text', label: 'Otoscope finding', numeric: false },
] as const;

export type MetricId = (typeof METRICS)[number]['id'];

export function metricById(id: string) {
  const found = METRICS.find(item => item.id === id);
  if (!found) throw new Error(`Unknown reading: ${id}`);
  return found;
}