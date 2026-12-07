import type {
  EmptySessionInput,
  EndState,
  LiveState,
  PatientSummary,
  PhysicianSummary,
  ReadingRequest,
  SessionAlert,
  SessionError,
  SessionFile,
  SessionRating,
  SessionReading,
  SessionTurn,
  Spoken,
  SummaryReply,
  SummaryVersion,
} from '@/types';

export type {
  EmptySessionInput,
  EndState,
  LiveState,
  PatientSummary,
  PhysicianSummary,
  ReadingRequest,
  SessionAlert,
  SessionError,
  SessionFile,
  SessionRating,
  SessionReading,
  SessionTurn,
  Spoken,
  SummaryReply,
  SummaryVersion,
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
