import { describe, expect, it } from 'vitest';
import {
  assertBloodPressurePair,
  hasReadingProblem,
  isValidAgeNumber,
  isValidAgeString,
  parseMeasurementValue,
  validateAccuracyScore,
  validateAnswerText,
  validateAppPort,
  validateBoothMode,
  validateCreateInput,
  validateIntakeForm,
  validateMeasurementCard,
  validateVoiceClipSize,
} from '@/validations';

describe('intake validations', () => {
  it('validates age strings and numbers within 0..130', () => {
    expect(isValidAgeString('0')).toBe(true);
    expect(isValidAgeString('42')).toBe(true);
    expect(isValidAgeString('130')).toBe(true);
    expect(isValidAgeString('131')).toBe(false);
    expect(isValidAgeString('-1')).toBe(false);
    expect(isValidAgeString('12.5')).toBe(false);

    expect(isValidAgeNumber(0)).toBe(true);
    expect(isValidAgeNumber(130)).toBe(true);
    expect(isValidAgeNumber(131)).toBe(false);
    expect(isValidAgeNumber(12.5)).toBe(false);
  });

  it('flags invalid numeric readings including zero', () => {
    expect(hasReadingProblem('')).toBe(false);
    expect(hasReadingProblem('98.6')).toBe(false);
    expect(hasReadingProblem('0')).toBe(true);
    expect(hasReadingProblem('abc')).toBe(true);
  });

  it('validates intake form fields and BP pairing', () => {
    const errors = validateIntakeForm({
      voice: false,
      assistant: true,
      doctor: '  ',
      age: '999',
      sex: 'F',
      pregnancy: '',
      readings: { bp_systolic: '120', bp_diastolic: '', spo2: '0' },
    });
    expect(errors.consent).toBeDefined();
    expect(errors.doctor).toBeDefined();
    expect(errors.age).toBeDefined();
    expect(errors.pregnancy).toBeDefined();
    expect(errors.bp).toBeDefined();
    expect(errors.spo2).toBeDefined();
  });

  it('validates server create input', () => {
    expect(
      validateCreateInput({
        confirmedBy: 'Dr. Reyes',
        age: 35,
        sex: 'M',
        pregnancyStatus: 'not_applicable',
        speechLanguage: 'en-US',
        readings: [],
      }),
    ).toBeNull();

    expect(
      validateCreateInput({
        confirmedBy: 'Dr. Reyes',
        age: 35,
        sex: 'M',
        pregnancyStatus: 'pregnant',
        speechLanguage: 'en-US',
        readings: [],
      }),
    ).toMatch(/not applicable/i);
  });
});

describe('measurement and session validations', () => {
  it('parses measurement values and enforces BP pairing', () => {
    expect(parseMeasurementValue('spo2', '98')).toBe(98);
    expect(() => parseMeasurementValue('spo2', '0')).toThrow(/not allowed/i);
    expect(() => assertBloodPressurePair(new Set(['bp_systolic']))).toThrow(/both numbers/i);
  });

  it('requires failure reason when any measurement is blank', () => {
    const missingReason = validateMeasurementCard([{ metric: 'spo2', value: '' }], '');
    expect(missingReason.error).toMatch(/Add a reason/i);

    const withReason = validateMeasurementCard([{ metric: 'spo2', value: '' }], 'Device broken');
    expect(withReason.error).toBeNull();
    expect(withReason.normalizedReason).toBe('Device broken');
  });

  it('validates answer text, accuracy, voice clip size, mode, and port', () => {
    expect(validateAnswerText('   ')).not.toBeNull();
    expect(validateAnswerText('Headache')).toBeNull();
    expect(validateAccuracyScore(5)).toBeNull();
    expect(validateAccuracyScore(6)).not.toBeNull();
    expect(validateVoiceClipSize(199)).not.toBeNull();
    expect(validateVoiceClipSize(200)).toBeNull();
    expect(validateBoothMode('demo')).toBe(true);
    expect(validateBoothMode('invalid')).toBe(false);
    expect(validateAppPort(3000)).toBe(true);
    expect(validateAppPort(0)).toBe(false);
  });
});
