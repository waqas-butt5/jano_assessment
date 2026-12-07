import { METRICS } from '@/constants';
import { metricById } from '@/lib/metrics';
import type {
  InitialMeasurements,
  MeasurementItem,
  MeasurementSubmission,
  MeasurementTask,
  ReadingInput,
} from '@/types';
import { assertBloodPressurePair, parseMeasurementValue } from '@/validations';

export type { InitialMeasurements, MeasurementItem, MeasurementSubmission, MeasurementTask, ReadingInput };

export function buildInitialMeasurements(readings: ReadingInput[], now: string, uuid: () => string): InitialMeasurements | null {
  const filled = readings.filter(item => item.value.trim() !== '');
  assertBloodPressurePair(new Set(filled.map(item => item.metric)));
  if (filled.length === 0) return null;
  const measurements = filled.map(item => ({
    measurement_id: uuid(),
    metric: item.metric,
    value: parseMeasurementValue(item.metric, item.value),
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
      value: parseMeasurementValue(metric, raw),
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