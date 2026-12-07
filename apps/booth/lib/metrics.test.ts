import { describe, expect, it } from 'vitest';
import { METRICS } from './metrics.js';

describe('METRICS', () => {
  it('lists the seven booth readings with units', () => {
    expect(METRICS.filter(item => item.numeric).map(item => item.id)).toEqual([
      'bp_systolic', 'bp_diastolic', 'spo2', 'heart_rate', 'temperature_c', 'height_cm', 'weight_kg',
    ]);
    expect(METRICS.find(item => item.id === 'temperature_c')?.unit).toBe('°C');
  });
});