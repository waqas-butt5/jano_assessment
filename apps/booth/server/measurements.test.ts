import { describe, expect, it } from 'vitest';
import { buildInitialMeasurements, buildMeasurementSubmission } from './measurements.js';

const ids = ['aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'];
const uuid = () => ids.shift()!;

describe('buildInitialMeasurements', () => {
  it('returns null when every reading was left empty', () => {
    expect(buildInitialMeasurements([], '2026-12-07T08:00:00.000Z', uuid)).toBeNull();
  });

  it('omits blanks and never sends zero', () => {
    const body = buildInitialMeasurements(
      [
        { metric: 'temperature_c', value: '37.8' },
        { metric: 'spo2', value: '' },
      ],
      '2026-12-07T08:00:00.000Z',
      () => 'cccccccc-cccc-4ccc-8ccc-cccccccccccc',
    );
    expect(body).toMatchObject({ outcome: 'not_completed' });
    expect(body!.measurements.map(item => item.metric)).toEqual(['temperature_c']);
    expect(body!.failure_reason).toMatch(/Oxygen saturation/);
    expect(() => buildInitialMeasurements([{ metric: 'heart_rate', value: '0' }], '2026-12-07T08:00:00.000Z', uuid)).toThrow(/leave it blank/);
  });

  it('requires both blood pressure numbers', () => {
    expect(() => buildInitialMeasurements([{ metric: 'bp_systolic', value: '120' }], '2026-12-07T08:00:00.000Z', uuid)).toThrow(/both/);
  });
});

describe('buildMeasurementSubmission', () => {
  it('keeps the legacy request id spelling and drops readings that were not taken', () => {
    const body = buildMeasurementSubmission(
      { mearsument_request_id: 'dddddddd-dddd-4ddd-8ddd-dddddddddddd', metrics: ['bp_systolic', 'bp_diastolic'], reason: 'Need a current blood pressure.', repeat_measurement_ids: null },
      [{ metric: 'bp_systolic', value: '148' }, { metric: 'bp_diastolic', value: '96' }],
      null,
      '2026-12-07T08:00:00.000Z',
      () => 'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee',
    );
    expect(body.mearsument_request_id).toBe('dddddddd-dddd-4ddd-8ddd-dddddddddddd');
    expect(body.outcome).toBe('completed');
    expect(body.failure_reason).toBeNull();
    expect(body.measurements).toHaveLength(2);
    expect(body.measurements[0].repeat_of_measurement_id).toBeNull();
    expect(body.measurements[0].unit).toBe('mmHg');
  });

  it('asks for a reason when a requested reading is missing', () => {
    expect(() => buildMeasurementSubmission(
      { mearsument_request_id: 'dddddddd-dddd-4ddd-8ddd-dddddddddddd', metrics: ['bp_systolic', 'bp_diastolic'], reason: 'Need a current blood pressure.' },
      [{ metric: 'bp_systolic', value: '148' }, { metric: 'bp_diastolic', value: '' }],
      null,
      '2026-12-07T08:00:00.000Z',
      () => 'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee',
    )).toThrow(/reason/);
  });
});