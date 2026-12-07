import type { BoothTurn, CloseReason } from '@/types/booth';

export const STEPS = [
  'Consent and details',
  'Conversation',
  'Patient summary',
  'Doctor review',
] as const;

export const STOP_REASONS: { value: CloseReason; label: string }[] = [
  { value: 'patient_exit', label: 'Patient left' },
  { value: 'consent_withdrawn', label: 'Consent withdrawn' },
  { value: 'staff_terminated', label: 'Staff stopped' },
];

export const TURN_TEXT: Record<BoothTurn, string> = {
  patient: "Patient's turn",
  doctor: "Doctor's turn",
  ai: 'AI is working',
  urgent: 'Stop and attend to the patient',
};

export const TURN_STYLE: Record<BoothTurn, string> = {
  patient: 'border-accent/35 bg-accent/10 text-foreground',
  doctor: 'border-primary/20 bg-secondary text-primary',
  ai: 'border-border bg-muted/90 text-secondary-ink',
  urgent: 'border-destructive/40 bg-danger-tint text-danger-surface',
};

export const HEALTH_POLL_INTERVAL_MS = 15_000;
export const TICK_POLL_INTERVAL_MS = 1_000;
export const SLOW_POLL_THRESHOLD_MS = 5_000;
export const API_SHORT_TIMEOUT_MS = 10_000;
export const API_LONG_TIMEOUT_MS = 120_000;

export const LOAD_ERROR = 'The booth could not load the session in progress.';
export const REACH_ERROR = 'The booth could not reach the server. Try again.';
export const DEFAULT_REQUEST_ERROR = 'The request could not be completed.';
export const TIMEOUT_ERROR_MESSAGE = 'The booth did not answer in time. Try again.';

export const AI_READY_MESSAGE = 'The AI service is ready.';
export const AI_DOWN_MESSAGE = 'The AI service is not running.';

export const BOOTH_ENV_DEFAULTS: Record<string, string> = {
  BOOTH_AI_MODE: 'demo',
  BOOTH_AI_PROFILE: 'glm-flashx',
  AI_BASE_URL: 'http://127.0.0.1:8000',
  AI_SERVICE_TOKEN: '',
  APP_PORT: '3000',
  SESSIONS_DIR: '',
};
