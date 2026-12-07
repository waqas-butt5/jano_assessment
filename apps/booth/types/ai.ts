import type { InitialMeasurements } from './measurements';
import type { PatientSex, PregnancyStatus } from './booth';

export interface CallLog {
  at: string;
  method: string;
  path: string;
  status: number;
  ms: number;
  request_id: string;
  request: unknown;
  response: unknown;
}

export interface AiCall {
  key: string;
  requestId: string;
  method: 'POST';
  path: string;
  body: unknown;
  kind: string;
}

export type Replay = Pick<AiCall, 'key' | 'requestId'> | undefined;

export interface AiClientOptions {
  baseUrl: string;
  token: string;
  onLog: (entry: CallLog) => void;
  fetchImpl?: typeof fetch;
  now?: () => string;
  uuid?: () => string;
}

export interface MessageBody {
  message_id: string;
  reply_to_question_id: string;
  text: string;
  occurred_at: string;
}

export interface SummaryBody {
  message_id: string;
  summary_id: string;
  summary_version: number;
  text: string;
  occurred_at: string;
}

export interface RegisterBody {
  consultation_id: string;
  age: number;
  sex: PatientSex;
  pregnancy_status: PregnancyStatus;
  initial_measurements: InitialMeasurements | null;
}

export interface Notification {
  endpoint: string;
  payload: {
    sequence?: number;
    summary_id?: string;
    summary_version?: number;
    patient_confirmation_text?: string;
  };
}
