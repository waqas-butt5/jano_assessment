import { METRICS } from '@/constants/metrics';
import type { MetricId } from '@/types/measurements';

export { METRICS };
export type { MetricId };

export function metricById(id: string) {
  const found = METRICS.find((item) => item.id === id);
  if (!found) throw new Error(`Unknown reading: ${id}`);
  return found;
}
