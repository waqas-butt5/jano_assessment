import { randomUUID } from 'node:crypto';

export class AiError extends Error {
  replay?: { key: string; requestId: string };
  constructor(message: string, readonly status: number, readonly code: string, readonly retryable: boolean) {
    super(message);
  }
}

export type CallLog = {
  at: string;
  method: string;
  path: string;
  status: number;
  ms: number;
  request_id: string;
  request: unknown;
  response: unknown;
};

export type AiCall = { key: string; requestId: string; method: 'POST'; path: string; body: unknown; kind: string };

type Options = {
  baseUrl: string;
  token: string;
  onLog: (entry: CallLog) => void;
  fetchImpl?: typeof fetch;
  now?: () => string;
  uuid?: () => string;
};

export class AiClient {
  constructor(private readonly options: Options) {}

  async request(method: 'GET' | 'POST', path: string, body: unknown, replay?: Pick<AiCall, 'key' | 'requestId'>): Promise<unknown> {
    const requestId = replay?.requestId ?? (this.options.uuid ?? randomUUID)();
    const key = replay?.key ?? (method === 'POST' ? (this.options.uuid ?? randomUUID)() : '');
    const headers: Record<string, string> = { 'X-Request-ID': requestId, Accept: 'application/json' };
    if (method === 'POST') headers['Idempotency-Key'] = key;
    if (this.options.token) headers.Authorization = `Bearer ${this.options.token}`;
    if (body !== null && body !== undefined) headers['Content-Type'] = 'application/json';
    const started = Date.now();
    let status = 0;
    let payload: unknown = null;
    try {
      const response = await (this.options.fetchImpl ?? fetch)(this.options.baseUrl + path, {
        method,
        headers,
        body: body !== null && body !== undefined ? JSON.stringify(body) : undefined,
      });
      status = response.status;
      const text = await response.text();
      payload = text ? JSON.parse(text) : null;
      if (!response.ok) {
        const errorBody = payload as { error?: { code?: string; message?: string; retryable?: boolean } } | null;
        const message = errorBody?.error?.message || `The AI service returned status ${status}.`;
        const failure = new AiError(message, status, errorBody?.error?.code || 'http_error', Boolean(errorBody?.error?.retryable));
        if (method === 'POST') failure.replay = { key, requestId };
        throw failure;
      }
      return payload;
    } catch (error) {
      if (error instanceof AiError) throw error;
      const failure = new AiError('The AI service is not responding. Check that it is running, then try again.', 0, 'unreachable', true);
      if (method === 'POST') failure.replay = { key, requestId };
      payload = { error: { code: failure.code, message: failure.message, retryable: true } };
      throw failure;
    } finally {
      this.options.onLog({
        at: (this.options.now ?? (() => new Date().toISOString()))(),
        method,
        path,
        status,
        ms: Date.now() - started,
        request_id: requestId,
        request: body ?? null,
        response: payload,
      });
    }
  }
}