import { DEFAULT_SPEECH_LANGUAGE } from '@/constants/intake';
import type {
  AnswerInput,
  BoothView,
  CloseReason,
  FinishInput,
  HealthStatus,
  ReadingsInput,
  StartInput,
} from '@/types/booth';

export type { AnswerInput, BoothView, CloseReason, FinishInput, HealthStatus, ReadingsInput, StartInput };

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
    speechLanguage: DEFAULT_SPEECH_LANGUAGE,
  };
}
