import { METRICS, metricById } from '../lib/metrics.js';

export type ReadingInput = { metric: string; value: string };

export type MeasurementItem = {
  measurement_id: string;
  metric: string;
  value: number | string;
  unit: string;
  measured_at: string;
  source: 'manual';
  device_id: null;
  repeat_of_measurement_id: string | null;
};

export type InitialMeasurements = {
  collection_id: string;
  outcome: 'completed' | 'not_completed';
  failure_reason: string | null;
  measurements: MeasurementItem[];
};

export type MeasurementTask = {
  mearsument_request_id: string;
  metrics: string[];
  reason: string;
  repeat_measurement_ids?: Record<string, string> | null;
};

export type MeasurementSubmission = {
  mearsument_request_id: string;
  outcome: 'completed' | 'not_completed';
  failure_reason: string | null;
  measurements: MeasurementItem[];
};

function parseValue(metric: string, raw: string): number | string {
  const spec = metricById(metric);
  const trimmed = raw.trim();
  if (!trimmed) throw new Error(`${spec.label} is blank.`);
  if (trimmed === '0' || Number(trimmed) === 0) throw new Error(`A ${spec.label} of 0 is not allowed. Please leave it blank if it was not taken.`);
  if (!spec.numeric) return trimmed;
  const value = Number(trimmed);
  if (!Number.isFinite(value)) throw new Error(`${spec.label} must be a number.`);
  return value;
}

function assertBloodPressurePair(present: Set<string>) {
  const sys = present.has('bp_systolic');
  const dia = present.has('bp_diastolic');
  if (sys !== dia) throw new Error('Blood pressure needs both numbers, or leave both blank.');
}

export function buildInitialMeasurements(readings: ReadingInput[], now: string, uuid: () => string): InitialMeasurements | null {
  const filled = readings.filter(item => item.value.trim() !== '');
  assertBloodPressurePair(new Set(filled.map(item => item.metric)));
  if (filled.length === 0) return null;
  const measurements = filled.map(item => ({
    measurement_id: uuid(),
    metric: item.metric,
    value: parseValue(item.metric, item.value),
    unit: metricById(item.metric).unit,
    measured_at: now,
    source: 'manual' as const,
    device_id: null,
    repeat_of_measurement_id: null,
  }));
  const missing = METRICS.filter(item => item.numeric && !filled.some(reading => reading.metric === item.id));
  return {
    collection_id: uuid(),
    outcome: missing.length ? 'not_completed' : 'completed',
    failure_reason: missing.length ? `No initial readings provided for: ${missing.map(item => item.label).join(', ')}.` : null,
    measurements,
  };
}

export function buildMeasurementSubmission(
  task: MeasurementTask,
  entered: ReadingInput[],
  failureReason: string | null,
  now: string,
  uuid: () => string,
): MeasurementSubmission {
  const byMetric = new Map(entered.map(item => [item.metric, item.value]));
  const missing: string[] = [];
  const measurements: MeasurementItem[] = [];
  for (const metric of task.metrics) {
    const raw = (byMetric.get(metric) ?? '').trim();
    if (!raw) {
      missing.push(metricById(metric).label);
      continue;
    }
    measurements.push({
      measurement_id: uuid(),
      metric,
      value: parseValue(metric, raw),
      unit: metricById(metric).unit,
      measured_at: now,
      source: 'manual',
      device_id: null,
      repeat_of_measurement_id: task.repeat_measurement_ids?.[metric] ?? null,
    });
  }
  if (missing.length && !failureReason?.trim()) {
    throw new Error(`Add a reason for every reading you could not take (${missing.join(', ')}).`);
  }
  const outcome = missing.length ? 'not_completed' : 'completed';
  return {
    mearsument_request_id: task.mearsument_request_id,
    outcome,
    failure_reason: outcome === 'completed' ? null : failureReason!.trim(),
    measurements,
  };
}