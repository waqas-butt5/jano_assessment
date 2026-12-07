import { VALIDATION_MESSAGES } from '@/constants';
import { metricById } from '@/lib/metrics';
import type { ReadingInput } from '@/types';

export function parseMeasurementValue(metric: string, raw: string): number | string {
  const spec = metricById(metric);
  const trimmed = raw.trim();
  if (!trimmed) throw new Error(`${spec.label} is blank.`);
  if (trimmed === '0' || Number(trimmed) === 0) {
    throw new Error(`A ${spec.label} of 0 is not allowed. Please leave it blank if it was not taken.`);
  }
  if (!spec.numeric) return trimmed;
  const value = Number(trimmed);
  if (!Number.isFinite(value)) throw new Error(`${spec.label} must be a number.`);
  return value;
}

export function assertBloodPressurePair(present: Set<string>): void {
  const sys = present.has('bp_systolic');
  const dia = present.has('bp_diastolic');
  if (sys !== dia) throw new Error(VALIDATION_MESSAGES.BP_PAIR_REQUIRED);
}

export function validateMeasurementCard(
  readings: ReadingInput[],
  failureReason: string,
): { error: string | null; hasBlank: boolean; normalizedReason: string | null } {
  const hasBlank = readings.some((item) => item.value.trim() === '');
  const trimmedReason = failureReason.trim();
  if (hasBlank && !trimmedReason) {
    return { error: VALIDATION_MESSAGES.MEASUREMENT_REASON_REQUIRED, hasBlank, normalizedReason: null };
  }
  return { error: null, hasBlank, normalizedReason: hasBlank ? trimmedReason : null };
}
