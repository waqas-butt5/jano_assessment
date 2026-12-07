import type { LiveState, SessionFile } from './session/types.js';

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

export type BoothViewError = { message: string; retryable: boolean } | null;

function place(session: SessionFile, live: LiveState): { phase: BoothView['phase']; turn: BoothView['turn']; polling: boolean } {
  const waiting = live.waitingFor !== null;
  if (session.end_state === 'stopped') return { phase: 'stopped', turn: 'doctor', polling: waiting };
  if (session.alerts.length > 0 && !session.physician_summary) return { phase: 'alert', turn: 'urgent', polling: true };
  if (session.physician_summary && session.end_state === 'in_progress') return { phase: 'doctor_review', turn: 'doctor', polling: waiting };
  const unconfirmed = session.patient_summary.versions.length > 0 && session.patient_summary.confirmed_at === null;
  if (unconfirmed && live.waitingFor !== 'patient_summary') return { phase: 'patient_summary', turn: 'patient', polling: waiting };
  if (session.reading_requests.some(item => item.outcome === 'pending')) return { phase: 'measurement', turn: 'doctor', polling: waiting };
  const last = session.turns.at(-1);
  if (last && last.answer === null) return { phase: 'conversation', turn: 'patient', polling: waiting };
  return { phase: 'waiting', turn: 'ai', polling: waiting };
}

export function toView(session: SessionFile | null, live: LiveState | null, mode: 'demo' | 'model', error: BoothViewError = null): BoothView {
  if (!session) {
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
      error,
      polling: false,
      endState: null,
      reminderShown: live?.reminderShown ?? false,
      speechLanguage: 'en-US',
    };
  }
  const state: LiveState = live ?? {
    waitingFor: null,
    clarifyMessage: null,
    seenSequence: 0,
    pendingCall: null,
    speechLanguage: 'en-US',
    reminderShown: false,
    statusMessage: null,
    activeTask: null,
  };
  const unanswered = [...session.turns].reverse().find(turn => turn.answer === null) ?? null;
  const pending = [...session.reading_requests].reverse().find(item => item.outcome === 'pending') ?? null;
  const latest = session.patient_summary.versions.at(-1) ?? null;
  const lastAlert = session.alerts.at(-1) ?? null;
  const placed = place(session, state);
  return {
    consultationId: session.consultation_id,
    phase: placed.phase,
    turn: placed.turn,
    mode,
    question: unanswered ? { id: unanswered.question_id, text: unanswered.question_text, number: unanswered.index } : null,
    transcript: session.turns.map(turn => ({ question: turn.question_text, answer: turn.answer?.sent_text ?? null })),
    measurement: pending ? { requestId: pending.request_id, reason: pending.reason, metrics: pending.metrics } : null,
    alert: lastAlert ? { level: lastAlert.level, message: lastAlert.reason } : null,
    patientSummary: latest
      ? { summaryId: latest.summary_id, version: latest.version, text: latest.text, clarify: state.clarifyMessage }
      : null,
    physicianSummaryText: session.physician_summary?.text ?? null,
    statusMessage: state.statusMessage,
    error,
    polling: placed.polling,
    endState: session.end_state,
    reminderShown: state.reminderShown,
    speechLanguage: state.speechLanguage,
  };
}
