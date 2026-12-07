export type BoothView = {
  consultationId: string | null;
  phase: 'intake' | 'conversation' | 'measurement' | 'waiting' | 'alert' | 'patient_summary' | 'doctor_review' | 'stopped';
  turn: 'patient' | 'doctor' | 'ai' | 'urgent';
  mode: 'demo' | 'model';
  question: { id: string; text: string; number: number } | null;
  transcript: { question: string; answer: string | null }[];
  measurement: { requestId: string; reason: string; metrics: string[] } | null;
  alert: { level: string; message: string } | null;
  patientSummary: { summaryId: string; version: number; text: string; clarify: string | null } | null;
  physicianSummaryText: string | null;
  statusMessage: string | null;
  error: { message: string; retryable: boolean } | null;
  polling: boolean;
  endState: 'in_progress' | 'completed' | 'alert' | 'stopped' | 'error' | null;
  reminderShown: boolean;
  speechLanguage: string;
};

export type HealthStatus = {
  ai: 'up' | 'down';
  mode: 'demo' | 'model';
  message: string;
};

export type CloseReason = 'patient_exit' | 'consent_withdrawn' | 'staff_terminated';

export type AnswerInput = {
  text: string;
  mode: 'voice' | 'typed';
  sttRaw: string | null;
  speechLanguage: string | null;
  audioBase64: string | null;
};

export type ReadingsInput = {
  readings: { metric: string; value: string }[];
  failureReason: string | null;
};

export type FinishInput = {
  accuracy: number | null;
  missing: string;
  wrong: string;
  notes: string;
  ratedBy: string;
  skip: boolean;
};

export type StartInput = {
  confirmedBy: string;
  age: number;
  sex: 'F' | 'M' | 'other' | 'unknown';
  pregnancyStatus: 'not_pregnant' | 'pregnant' | 'not_applicable' | 'prefer_not_to_say';
  speechLanguage: string;
  readings: { metric: string; value: string }[];
};

export function intakeView(mode: BoothView['mode'] = 'demo'): BoothView {
  return {
    consultationId: null,
    phase: 'intake',
    turn: 'doctor',
    mode,
    question: null,
    transcript: [],
    measurement: null,
    alert: null,
    patientSummary: null,
    physicianSummaryText: null,
    statusMessage: null,
    error: null,
    polling: false,
    endState: null,
    reminderShown: false,
    speechLanguage: 'en-US',
  };
}
