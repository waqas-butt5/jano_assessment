import type { CloseReason, MeasurementSubmission, MessageBody, Replay, SummaryBody } from '@/types';
import type { AiClient } from './client.js';

export type { MessageBody, SummaryBody };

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

export function closeConsultation(client: AiClient, consultationId: string, reason: CloseReason, replay?: Replay) {
  return client.request('POST', `/v1/consultations/${id(consultationId)}/close`, { reason }, replay);
}