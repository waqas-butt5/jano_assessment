export interface MetricSpec {
  readonly id: string;
  readonly unit: string;
  readonly label: string;
  readonly numeric: boolean;
}

export type MetricId =
  | 'bp_systolic'
  | 'bp_diastolic'
  | 'spo2'
  | 'heart_rate'
  | 'temperature_c'
  | 'height_cm'
  | 'weight_kg'
  | 'stethoscope_finding'
  | 'stethoscope_capture_status'
  | 'spirometry'
  | 'otoscope_capture_status'
  | 'otoscope_finding';

export type NumericMetricId =
  | 'bp_systolic'
  | 'bp_diastolic'
  | 'spo2'
  | 'heart_rate'
  | 'temperature_c'
  | 'height_cm'
  | 'weight_kg';

export interface MeasurementItem {
  measurement_id: string;
  metric: string;
  value: number | string;
  unit: string;
  measured_at: string;
  source: 'manual';
  device_id: null;
  repeat_of_measurement_id: string | null;
}

export interface InitialMeasurements {
  collection_id: string;
  outcome: 'completed' | 'not_completed';
  failure_reason: string | null;
  measurements: MeasurementItem[];
}

export interface MeasurementTask {
  mearsument_request_id: string;
  metrics: string[];
  reason: string;
  repeat_measurement_ids?: Record<string, string> | null;
}

export interface MeasurementSubmission {
  mearsument_request_id: string;
  outcome: 'completed' | 'not_completed';
  failure_reason: string | null;
  measurements: MeasurementItem[];
}
