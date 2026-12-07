import type { AiCall } from '../ai/client.js';
import type { MeasurementTask } from '../measurements.js';

export type SessionReading = { metric: string; value: number; unit: string };

export type Spoken = {
  mode: 'voice' | 'typed';
  stt_raw_text: string | null;
  sent_text: string;
  edited: boolean;
  audio_file: string | null;
  speech_language: string | null;
  sent_at: string;
};

export type SessionTurn = {
  index: number;
  question_id: string;
  question_text: string;
  asked_at: string;
  answer: Spoken | null;
};

export type ReadingRequest = {
  request_id: string;
  requested_at: string;
  reason: string;
  metrics: string[];
  outcome: 'completed' | 'not_completed' | 'pending';
  submitted: SessionReading[];
  failure_reason: string | null;
  submitted_at: string | null;
};

export type SessionAlert = { at: string; level: string; reason: string };

export type SummaryVersion = {
  summary_id: string;
  version: number;
  received_at: string;
  text: string;
};

export type SummaryReply = Spoken & { summary_version: number };

export type PatientSummary = {
  versions: SummaryVersion[];
  replies: SummaryReply[];
  confirmed_at: string | null;
};

export type PhysicianSummary = { received_at: string; text: string };

export type SessionRating = {
  accuracy: number;
  missing: string;
  wrong: string;
  notes: string;
  rated_at: string;
  rated_by?: string;
};

export type SessionError = { at: string; where: string; message: string };

export type EndState = 'in_progress' | 'completed' | 'alert' | 'stopped' | 'error';

export type SessionFile = {
  schema_version: '1.0';
  consultation_id: string;
  started_at: string;
  ended_at: string | null;
  end_state: EndState;
  app: { name: string; version: string };
  ai: { base_url: string; mode: 'demo' | 'model'; profile: string | null };
  consent: {
    ai_conversation: true;
    audio_recording: boolean;
    confirmed_by: string | null;
    confirmed_at: string;
  };
  patient: {
    age: number;
    sex: 'F' | 'M' | 'other' | 'unknown';
    pregnancy_status: 'not_pregnant' | 'pregnant' | 'not_applicable' | 'prefer_not_to_say';
  };
  initial_readings: SessionReading[];
  turns: SessionTurn[];
  reading_requests: ReadingRequest[];
  alerts: SessionAlert[];
  patient_summary: PatientSummary;
  physician_summary: PhysicianSummary | null;
  rating: SessionRating | null;
  errors: SessionError[];
};

export type LiveState = {
  waitingFor: 'patient_summary' | 'physician_summary' | null;
  clarifyMessage: string | null;
  seenSequence: number;
  pendingCall: AiCall | null;
  speechLanguage: string;
  reminderShown: boolean;
  statusMessage: string | null;
  activeTask: MeasurementTask | null;
};

export function emptyLive(speechLanguage: string): LiveState {
  return {
    waitingFor: null,
    clarifyMessage: null,
    seenSequence: 0,
    pendingCall: null,
    speechLanguage,
    reminderShown: false,
    statusMessage: null,
    activeTask: null,
  };
}

export type EmptySessionInput = {
  consultationId: string;
  now: string;
  confirmedBy: string | null;
  age: number;
  sex: SessionFile['patient']['sex'];
  pregnancyStatus: SessionFile['patient']['pregnancy_status'];
  baseUrl: string;
  mode: 'demo' | 'model';
  profile: string | null;
  initialReadings: SessionReading[];
};

export function emptySession(input: EmptySessionInput): SessionFile {
  return {
    schema_version: '1.0',
    consultation_id: input.consultationId,
    started_at: input.now,
    ended_at: null,
    end_state: 'in_progress',
    app: { name: 'Jano Booth', version: '1.0.0' },
    ai: { base_url: input.baseUrl, mode: input.mode, profile: input.profile },
    consent: {
      ai_conversation: true,
      audio_recording: true,
      confirmed_by: input.confirmedBy,
      confirmed_at: input.now,
    },
    patient: {
      age: input.age,
      sex: input.sex,
      pregnancy_status: input.pregnancyStatus,
    },
    initial_readings: input.initialReadings,
    turns: [],
    reading_requests: [],
    alerts: [],
    patient_summary: { versions: [], replies: [], confirmed_at: null },
    physician_summary: null,
    rating: null,
    errors: [],
  };
}