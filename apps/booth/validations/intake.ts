import {
  AGE_MAX,
  AGE_MIN,
  NUMERIC_METRICS,
  VALID_PREGNANCIES,
  VALID_SEXES,
  VALIDATION_MESSAGES,
} from '@/constants';
import type { CreateInput, IntakeFormErrors, IntakeFormValues } from '@/types';

export function isValidAgeString(value: string): boolean {
  const trimmed = value.trim();
  if (!/^\d+$/.test(trimmed)) return false;
  const age = Number(trimmed);
  return age >= AGE_MIN && age <= AGE_MAX;
}

export function isValidAgeNumber(age: number): boolean {
  return Number.isInteger(age) && age >= AGE_MIN && age <= AGE_MAX;
}

export function hasReadingProblem(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed) return false;
  if (!/^\d+(\.\d+)?$/.test(trimmed) || Number(trimmed) === 0) return true;
  return false;
}

export function validateIntakeForm(values: IntakeFormValues): IntakeFormErrors {
  const errors: IntakeFormErrors = {};
  if (!values.voice || !values.assistant) {
    errors.consent = VALIDATION_MESSAGES.CONSENT_REQUIRED;
  }
  if (!values.doctor.trim()) {
    errors.doctor = VALIDATION_MESSAGES.DOCTOR_REQUIRED;
  }
  if (!isValidAgeString(values.age)) {
    errors.age = VALIDATION_MESSAGES.AGE_INVALID;
  }
  if (!values.sex) {
    errors.sex = VALIDATION_MESSAGES.SEX_REQUIRED;
  }
  if (values.sex !== 'M' && !values.pregnancy) {
    errors.pregnancy = VALIDATION_MESSAGES.PREGNANCY_REQUIRED;
  }
  for (const metric of NUMERIC_METRICS) {
    if (hasReadingProblem(values.readings[metric.id] ?? '')) {
      errors[metric.id] = VALIDATION_MESSAGES.READING_INVALID;
    }
  }
  const systolic = (values.readings.bp_systolic ?? '').trim();
  const diastolic = (values.readings.bp_diastolic ?? '').trim();
  if ((systolic === '') !== (diastolic === '')) {
    errors.bp = VALIDATION_MESSAGES.BP_PAIR_REQUIRED;
  }
  return errors;
}

export function validateCreateInput(input: CreateInput): string | null {
  if (!input.confirmedBy || !input.confirmedBy.trim()) {
    return VALIDATION_MESSAGES.CONFIRMED_BY_REQUIRED;
  }
  if (!isValidAgeNumber(input.age)) {
    return VALIDATION_MESSAGES.AGE_SERVER_INVALID;
  }
  if (!VALID_SEXES.has(input.sex)) {
    return VALIDATION_MESSAGES.SEX_SERVER_INVALID;
  }
  if (!VALID_PREGNANCIES.has(input.pregnancyStatus)) {
    return VALIDATION_MESSAGES.PREGNANCY_SERVER_INVALID;
  }
  if (input.sex === 'M' && input.pregnancyStatus !== 'not_applicable') {
    return VALIDATION_MESSAGES.PREGNANCY_NOT_APPLICABLE_FOR_MALE;
  }
  return null;
}
