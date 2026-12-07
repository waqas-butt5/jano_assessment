import type { InitialMeasurements } from '../measurements.js';
import type { AiCall, AiClient } from './client.js';

export type RegisterBody = {
  consultation_id: string;
  age: number;
  sex: 'F' | 'M' | 'other' | 'unknown';
  pregnancy_status: 'not_pregnant' | 'pregnant' | 'not_applicable' | 'prefer_not_to_say';
  initial_measurements: InitialMeasurements | null;
};

export type Notification = {
  endpoint: string;
  payload: {
    sequence?: number;
    summary_id?: string;
    summary_version?: number;
    patient_confirmation_text?: string;
  };
};

type Replay = Pick<AiCall, 'key' | 'requestId'> | undefined;

export function registerConsultation(client: AiClient, body: RegisterBody, replay?: Replay) {
  return client.request('POST', '/testing/api/consultations', body, replay);
}

export function listNotifications(client: AiClient, consultationId: string) {
  return client.request('GET', `/testing/api/notifications?consultation_id=${encodeURIComponent(consultationId)}`, null);
}