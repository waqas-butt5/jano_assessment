import type { AiCall } from './ai';
import type { AiMode, EndState, PatientSex, PregnancyStatus } from './booth';
import type { MeasurementTask } from './measurements';

export interface SessionReading {
  metric: string;
  value: number;
  unit: string;
}

export interface Spoken {
  mode: 'voice' | 'typed';
  stt_raw_text: string | null;
  sent_text: string;
  edited: boolean;
  audio_file: string | null;
  speech_language: string | null;
  sent_at: string;
}

export interface SessionTurn {
  index: number;
  question_id: string;
  question_text: string;
  asked_at: string;
  answer: Spoken | null;
}

export interface ReadingRequest {
  request_id: string;
  requested_at: string;
  reason: string;
  metrics: string[];
  outcome: 'completed' | 'not_completed' | 'pending';
  submitted: SessionReading[];
  failure_reason: string | null;
  submitted_at: string | null;
}

export interface SessionAlert {
  at: string;
  level: string;
  reason: string;
}

export interface SummaryVersion {
  summary_id: string;
  version: number;
  received_at: string;
  text: string;
}

export type SummaryReply = Spoken & { summary_version: number };

export interface PatientSummary {
  versions: SummaryVersion[];
  replies: SummaryReply[];
  confirmed_at: string | null;
}

export interface PhysicianSummary {
  received_at: string;
  text: string;
}

export interface SessionRating {
  accuracy: number;
  missing: string;
  wrong: string;
  notes: string;
  rated_at: string;
  rated_by?: string;
}

export interface SessionError {
  at: string;
  where: string;
  message: string;
}

export interface SessionFile {
  schema_version: '1.0';
  consultation_id: string;
  started_at: string;
  ended_at: string | null;
  end_state: EndState;
  app: { name: string; version: string };
  ai: { base_url: string; mode: AiMode; profile: string | null };
  consent: {
    ai_conversation: true;
    audio_recording: boolean;
    confirmed_by: string | null;
    confirmed_at: string;
  };
  patient: {
    age: number;
    sex: PatientSex;
    pregnancy_status: PregnancyStatus;
  };
  initial_readings: SessionReading[];
  turns: SessionTurn[];
  reading_requests: ReadingRequest[];
  alerts: SessionAlert[];
  patient_summary: PatientSummary;
  physician_summary: PhysicianSummary | null;
  rating: SessionRating | null;
  errors: SessionError[];
}

export interface LiveState {
  waitingFor: 'patient_summary' | 'physician_summary' | null;
  clarifyMessage: string | null;
  seenSequence: number;
  pendingCall: AiCall | null;
  speechLanguage: string;
  reminderShown: boolean;
  statusMessage: string | null;
  activeTask: MeasurementTask | null;
}

export interface EmptySessionInput {
  consultationId: string;
  now: string;
  confirmedBy: string | null;
  age: number;
  sex: PatientSex;
  pregnancyStatus: PregnancyStatus;
  baseUrl: string;
  mode: AiMode;
  profile: string | null;
  initialReadings: SessionReading[];
}

export interface OpenSession {
  folder: string;
  session: SessionFile;
  live: LiveState;
}

export interface Draft {
  mode: 'voice' | 'typed';
  sttRaw: string | null;
  speechLanguage: string | null;
  audioFile: string | null;
}

export interface ServiceOptions {
  sessionsDir: string;
  aiBaseUrl: string;
  token: string;
  mode: AiMode;
  profile: string | null;
  fetchImpl?: typeof fetch;
}

export interface BoothConfig {
  aiMode: AiMode;
  aiProfile: string | null;
  aiBaseUrl: string;
  aiServiceToken: string;
  appPort: number;
  sessionsDir: string;
}

export interface HttpDispatchOptions {
  config: BoothConfig;
  fetchImpl?: typeof fetch;
}
