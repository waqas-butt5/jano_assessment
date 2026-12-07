import {
  API_LONG_TIMEOUT_MS,
  API_SHORT_TIMEOUT_MS,
  DEFAULT_REQUEST_ERROR,
  LOAD_ERROR,
  REACH_ERROR,
} from '@/constants';
import type { AnswerInput, BoothView, CloseReason, FinishInput, HealthStatus, ReadingsInput, StartInput } from '@/types';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly retryable: boolean,
    readonly reminder = false,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function timeoutSignal(parent: AbortSignal | undefined, ms: number) {
  const timeout = typeof AbortSignal.timeout === 'function' ? AbortSignal.timeout(ms) : undefined;
  if (parent && timeout && typeof AbortSignal.any === 'function') return AbortSignal.any([parent, timeout]);
  return parent ?? timeout;
}

async function readBody(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function errorBody(body: unknown): { message: string; retryable: boolean; reminder: boolean } | null {
  if (!body || typeof body !== 'object' || !('error' in body)) return null;
  const error = (body as { error?: { message?: unknown; retryable?: unknown; reminder?: unknown } }).error;
  if (!error || typeof error.message !== 'string' || !error.message.trim()) return null;
  return { message: error.message, retryable: Boolean(error.retryable), reminder: Boolean(error.reminder) };
}

async function request(path: string, init: RequestInit, ms: number): Promise<unknown> {
  const signal = timeoutSignal(init.signal ?? undefined, ms);
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      signal,
      cache: 'no-store',
      headers: { Accept: 'application/json', ...init.headers },
    });
  } catch (error) {
    const name = typeof error === 'object' && error !== null && 'name' in error ? (error as { name?: unknown }).name : null;
    if (name === 'AbortError' || name === 'TimeoutError') throw error;
    throw new ApiError(REACH_ERROR, true);
  }
  const body = await readBody(response);
  if (!response.ok) {
    const parsed = errorBody(body);
    throw new ApiError(
      parsed?.message ?? DEFAULT_REQUEST_ERROR,
      parsed?.retryable ?? response.status >= 500,
      parsed?.reminder ?? false,
    );
  }
  return body;
}

export function getHealth(signal?: AbortSignal) {
  return request('/api/health', { method: 'GET', signal }, API_SHORT_TIMEOUT_MS) as Promise<HealthStatus>;
}

export function getCurrent(signal?: AbortSignal) {
  return request('/api/sessions/current', { method: 'GET', signal }, API_SHORT_TIMEOUT_MS) as Promise<BoothView>;
}

export function startSession(input: StartInput, signal?: AbortSignal) {
  return request(
    '/api/sessions',
    { method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input) },
    API_LONG_TIMEOUT_MS,
  ) as Promise<BoothView>;
}

export function retrySession(consultationId: string, signal?: AbortSignal) {
  return request(
    `/api/sessions/${encodeURIComponent(consultationId)}/retry`,
    { method: 'POST', signal },
    API_LONG_TIMEOUT_MS,
  ) as Promise<BoothView>;
}

export function postAnswer(consultationId: string, input: AnswerInput, signal?: AbortSignal) {
  return request(
    `/api/sessions/${encodeURIComponent(consultationId)}/answers`,
    { method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input) },
    API_LONG_TIMEOUT_MS,
  ) as Promise<BoothView>;
}

export function closeSession(consultationId: string, reason: CloseReason, signal?: AbortSignal) {
  return request(
    `/api/sessions/${encodeURIComponent(consultationId)}/close`,
    { method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ reason }) },
    API_LONG_TIMEOUT_MS,
  ) as Promise<BoothView>;
}

export function postMeasurements(consultationId: string, input: ReadingsInput, signal?: AbortSignal) {
  return request(
    `/api/sessions/${encodeURIComponent(consultationId)}/measurements`,
    { method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input) },
    API_LONG_TIMEOUT_MS,
  ) as Promise<BoothView>;
}

export function postSummaryReply(consultationId: string, input: AnswerInput, signal?: AbortSignal) {
  return request(
    `/api/sessions/${encodeURIComponent(consultationId)}/summary-replies`,
    { method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input) },
    API_LONG_TIMEOUT_MS,
  ) as Promise<BoothView>;
}

export function postTick(consultationId: string, signal?: AbortSignal) {
  return request(
    `/api/sessions/${encodeURIComponent(consultationId)}/tick`,
    { method: 'POST', signal },
    API_LONG_TIMEOUT_MS,
  ) as Promise<BoothView>;
}

export function postFinish(consultationId: string, input: FinishInput, signal?: AbortSignal) {
  return request(
    `/api/sessions/${encodeURIComponent(consultationId)}/finish`,
    { method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input) },
    API_LONG_TIMEOUT_MS,
  ) as Promise<BoothView>;
}

export type { AnswerInput, ReadingsInput };
export { LOAD_ERROR };
