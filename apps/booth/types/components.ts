import type { ReactNode } from 'react';
import type {
  AiMode,
  AnswerInput,
  BoothAlert,
  BoothPhase,
  BoothQuestion,
  BoothTurn,
  BoothViewError,
  CloseReason,
  FinishInput,
  PatientSex,
  PregnancyStatus,
  ReadingInput,
  StartInput,
  TranscriptEntry,
} from './booth';
import type { NumericMetricId } from './measurements';

export interface ErrorBannerProps {
  id?: string;
  message: string;
  retryable: boolean;
  busy?: boolean;
  onRetry?: () => void;
}

export interface HeaderProps {
  phase?: BoothPhase;
  mode: AiMode;
  aiDown?: boolean;
  savedNotice?: boolean;
  showStopSession?: boolean;
  stopDisabled?: boolean;
  onStop?: (reason: CloseReason) => void;
}

export interface PhysicianSection {
  heading: string | null;
  items: string[];
}

export interface PhysicianTextProps {
  text: string;
}

export interface SpeakBoxProps {
  language: string;
  value: string;
  onChange: (value: string) => void;
  disabled: boolean;
  onAudio?: (blob: Blob | null) => void;
  onRaw?: (text: string | null) => void;
  onVoiceUsed?: () => void;
  variant?: 'panel' | 'embedded';
  actions?: ReactNode;
}

export interface StopDialogProps {
  onStop: (reason: CloseReason) => void;
  disabled?: boolean;
}

export interface TurnBannerProps {
  turn: BoothTurn;
}

export interface WaitingPanelProps {
  message: string | null;
  slow: boolean;
}

export interface PageHeadingProps {
  title: string;
  description?: string;
}

export interface SectionPanelProps {
  title?: string;
  description?: string;
  children: ReactNode;
  className?: string;
}

export interface SessionMetaProps {
  mode: AiMode;
  aiDown?: boolean;
  savedNotice?: boolean;
  showStopSession?: boolean;
  stopDisabled?: boolean;
  onStop?: (reason: CloseReason) => void;
}

export interface StepProgressProps {
  phase?: BoothPhase;
  className?: string;
}

export interface TranscriptListProps {
  transcript: TranscriptEntry[];
}

export interface AlertScreenProps {
  alert: BoothAlert;
  physicianSummaryText: string | null;
  statusMessage: string | null;
  polling: boolean;
  error?: BoothViewError;
  busy?: boolean;
  onRetry?: () => void;
  onOpenSummary?: () => void;
}

export interface ConversationProps {
  question: BoothQuestion | null;
  transcript: TranscriptEntry[];
  phase: 'conversation' | 'waiting';
  polling: boolean;
  statusMessage: string | null;
  error: BoothViewError;
  busy: boolean;
  language: string;
  onSend: (input: AnswerInput) => void | Promise<void>;
  onRetry: () => void;
}

export interface DoctorReviewProps {
  text: string;
  alert: BoothAlert | null;
  reminderShown: boolean;
  busy: boolean;
  error: string | null;
  retryable?: boolean;
  onFinish: (input: FinishInput) => void;
  onRetry?: () => void;
}

export type IntakeSex = PatientSex | '';
export type IntakePregnancy = PregnancyStatus | '';

export type IntakeErrorKey = 'consent' | 'doctor' | 'age' | 'sex' | 'pregnancy' | 'bp' | NumericMetricId;
export type IntakeFormErrors = Partial<Record<IntakeErrorKey, string>>;

export interface IntakeFormValues {
  voice: boolean;
  assistant: boolean;
  doctor: string;
  age: string;
  sex: IntakeSex;
  pregnancy: IntakePregnancy;
  readings: Record<string, string>;
}

export interface IntakeFormProps {
  busy: boolean;
  error: string | null;
  onStart: (input: StartInput) => void;
}

export interface MeasurementCardProps {
  reason: string;
  metrics: string[];
  error: string | null;
  busy: boolean;
  onSubmit: (readings: ReadingInput[], failureReason: string | null) => void;
}

export interface PatientSummaryProps {
  version: number;
  text: string;
  clarify: string | null;
  polling: boolean;
  statusMessage: string | null;
  busy: boolean;
  language: string;
  aiMode?: AiMode;
  error?: BoothViewError;
  onSend: (input: AnswerInput) => void | Promise<void>;
  onRetry?: () => void;
}

export interface StoppedScreenProps {
  onNextPatient: () => void;
}
