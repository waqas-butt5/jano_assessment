import type { Notification, RegisterBody, Replay } from '@/types';
import type { AiClient } from './client.js';

export type { Notification, RegisterBody };

export function registerConsultation(client: AiClient, body: RegisterBody, replay?: Replay) {
  const payload = {
    ...body,
    sex: body.sex === 'unknown' ? 'not_provided' : body.sex,
  };
  return client.request('POST', '/testing/api/consultations', payload, replay);
}

export function listNotifications(client: AiClient, consultationId: string) {
  return client.request('GET', `/testing/api/notifications?consultation_id=${encodeURIComponent(consultationId)}`, null);
}