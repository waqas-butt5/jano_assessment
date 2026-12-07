export type BoothPhase =
  | 'intake'
  | 'conversation'
  | 'measurement'
  | 'waiting'
  | 'alert'
  | 'patient_summary'
  | 'doctor_review'
  | 'stopped';

export type BoothTurn = 'patient' | 'doctor' | 'ai' | 'urgent';

export type AiMode = 'demo' | 'model';

export type PatientSex = 'F' | 'M' | 'other' | 'unknown';

export type PregnancyStatus = 'not_pregnant' | 'pregnant' | 'not_applicable' | 'prefer_not_to_say';

export type EndState = 'in_progress' | 'completed' | 'alert' | 'stopped' | 'error';

export type CloseReason = 'patient_exit' | 'consent_withdrawn' | 'staff_terminated';

export interface BoothQuestion {
  id: string;
  text: string;
  number: number;
}

export interface TranscriptEntry {
  question: string;
  answer: string | null;
}

export interface BoothMeasurementPrompt {
  requestId: string;
  reason: string;
  metrics: string[];
}

export interface BoothAlert {
  level: string;
  message: string;
}

export interface BoothPatientSummary {
  summaryId: string;
  version: number;
  text: string;
  clarify: string | null;
}

export interface BoothViewErrorDetails {
  message: string;
  retryable: boolean;
}

export type BoothViewError = BoothViewErrorDetails | null;

export interface BoothView {
  consultationId: string | null;
  phase: BoothPhase;
  turn: BoothTurn;
  mode: AiMode;
  question: BoothQuestion | null;
  transcript: TranscriptEntry[];
  measurement: BoothMeasurementPrompt | null;
  alert: BoothAlert | null;
  patientSummary: BoothPatientSummary | null;
  physicianSummaryText: string | null;
  statusMessage: string | null;
  error: BoothViewError;
  polling: boolean;
  endState: EndState | null;
  reminderShown: boolean;
  speechLanguage: string;
}

export interface HealthStatus {
  ai: 'up' | 'down';
  mode: AiMode;
  message: string;
}

export interface ReadingInput {
  metric: string;
  value: string;
}

export interface AnswerInput {
  text: string;
  mode: 'voice' | 'typed';
  sttRaw: string | null;
  speechLanguage: string | null;
  audioBase64: string | null;
}

export interface ReadingsInput {
  readings: ReadingInput[];
  failureReason: string | null;
}

export interface FinishInput {
  accuracy: number | null;
  missing: string;
  wrong: string;
  notes: string;
  ratedBy: string;
  skip: boolean;
}

export interface StartInput {
  confirmedBy: string;
  age: number;
  sex: PatientSex;
  pregnancyStatus: PregnancyStatus;
  speechLanguage: string;
  readings: ReadingInput[];
}

export type CreateInput = StartInput;
