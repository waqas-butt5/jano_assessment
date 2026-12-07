import type { PatientSex, PregnancyStatus } from '@/types/booth';

export const CONSENT_VOICE = 'The patient agrees to their voice being recorded and stored with this session.';
export const CONSENT_AI =
  'The patient understands they will talk with an AI assistant before seeing the doctor, and can stop at any time.';

export const AGE_MIN = 0;
export const AGE_MAX = 130;

export const DEFAULT_SPEECH_LANGUAGE = 'en-US';

export const SEX_OPTIONS = [
  { value: 'F', label: 'Female' },
  { value: 'M', label: 'Male' },
  { value: 'other', label: 'Other' },
  { value: 'unknown', label: 'Not provided' },
] as const;

export const PREGNANCY_OPTIONS = [
  { value: 'not_pregnant', label: 'Not pregnant' },
  { value: 'pregnant', label: 'Pregnant' },
  { value: 'not_applicable', label: 'Not applicable' },
  { value: 'prefer_not_to_say', label: 'Prefer not to say' },
] as const;

export const SPEECH_LANGUAGE_OPTIONS = [
  { value: 'en-US', label: 'English' },
  { value: 'fil-PH', label: 'Filipino' },
] as const;

export const ACCURACY_OPTIONS = ['1', '2', '3', '4', '5'] as const;

export const VALID_SEXES = new Set<PatientSex>(['F', 'M', 'other', 'unknown']);
export const VALID_PREGNANCIES = new Set<PregnancyStatus>([
  'not_pregnant',
  'pregnant',
  'not_applicable',
  'prefer_not_to_say',
]);
export const VALID_ACCURACY_SCORES = new Set<number>([1, 2, 3, 4, 5]);

export const MIN_VOICE_CLIP_BYTES = 200;
