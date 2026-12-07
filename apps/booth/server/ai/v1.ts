import type { MeasurementSubmission } from '../measurements.js';
import type { AiCall, AiClient } from './client.js';

export type MessageBody = { message_id: string; reply_to_question_id: string; text: string; occurred_at: string };
export type SummaryBody = { message_id: string; summary_id: string; summary_version: number; text: string; occurred_at: string };
type Replay = Pick<AiCall, 'key' | 'requestId'> | undefined;

function id(consultationId: string) {
  return encodeURIComponent(consultationId);
}

export function startConsultation(client: AiClient, consultationId: string, replay?: Replay) {
  return client.request('POST', '/v1/consultations', { consultation_id: consultationId }, replay);
}

export function postMessage(client: AiClient, consultationId: string, body: MessageBody, replay?: Replay) {
  return client.request('POST', `/v1/consultations/${id(consultationId)}/messages`, body, replay);
}

export function postMeasurement(client: AiClient, consultationId: string, body: MeasurementSubmission, replay?: Replay) {
  return client.request('POST', `/v1/consultations/${id(consultationId)}/measurements`, body, replay);
}

export function getStatus(client: AiClient, consultationId: string) {
  return client.request('GET', `/v1/consultations/${id(consultationId)}/status`, null);
}

export function postSummaryConfirmation(client: AiClient, consultationId: string, body: SummaryBody, replay?: Replay) {
  return client.request('POST', `/v1/consultations/${id(consultationId)}/summary-confirmations`, body, replay);
}

export function getPhysicianSummary(client: AiClient, consultationId: string) {
  return client.request('GET', `/v1/consultations/${id(consultationId)}/physician_summary`, null);
}

export function closeConsultation(client: AiClient, consultationId: string, reason: 'patient_exit' | 'consent_withdrawn' | 'staff_terminated', replay?: Replay) {
  return client.request('POST', `/v1/consultations/${id(consultationId)}/close`, { reason }, replay);
}