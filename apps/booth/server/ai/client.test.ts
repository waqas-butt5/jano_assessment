import { describe, expect, it } from 'vitest';
import { AiClient, AiError } from './client.js';

describe('AiClient', () => {
  it('sends the contract headers and hides the token from the log', async () => {
    const logs: unknown[] = [];
    let seen: Headers | undefined;
    const client = new AiClient({
      baseUrl: 'http://127.0.0.1:8000',
      token: 'booth-token-value',
      onLog: entry => logs.push(entry),
      uuid: () => '11111111-1111-4111-8111-111111111111',
      now: () => '2026-12-07T08:00:00.000Z',
      fetchImpl: (async (_url, init) => {
        seen = new Headers(init?.headers);
        return new Response(JSON.stringify({ ok: true }), { status: 201 });
      }) as typeof fetch,
    });
    await client.request('POST', '/v1/consultations', { consultation_id: 'abc' });
    expect(seen?.get('authorization')).toBe('Bearer booth-token-value');
    expect(seen?.get('x-request-id')).toBe('11111111-1111-4111-8111-111111111111');
    expect(seen?.get('idempotency-key')).toBe('11111111-1111-4111-8111-111111111111');
    expect(JSON.stringify(logs)).not.toMatch(/booth-token-value|authorization/i);
  });

  it('reuses the idempotency key and reports a retryable outage', async () => {
    const client = new AiClient({
      baseUrl: 'http://127.0.0.1:8000',
      token: '',
      onLog: () => undefined,
      fetchImpl: (async () => { throw new Error('connect ECONNREFUSED'); }) as typeof fetch,
    });
    await expect(client.request('POST', '/v1/consultations', { consultation_id: 'abc' }, { key: 'same-key', requestId: 'same-id' })).rejects.toMatchObject({
      status: 0,
      retryable: true,
      replay: { key: 'same-key', requestId: 'same-id' },
    });
    try {
      await client.request('GET', '/v1/consultations/abc/status', null);
    } catch (error) {
      expect(error).toBeInstanceOf(AiError);
      expect((error as AiError).message).toMatch(/not responding/);
    }
  });

  it('reads the AI error object', async () => {
    const client = new AiClient({
      baseUrl: 'http://127.0.0.1:8000',
      token: '',
      onLog: () => undefined,
      fetchImpl: (async () => new Response(JSON.stringify({ error: { code: 'conflict', message: 'Idempotency key was reused with a different body.', retryable: false } }), { status: 409 })) as typeof fetch,
    });
    await expect(client.request('POST', '/v1/x', { a: 1 })).rejects.toMatchObject({ status: 409, retryable: false, code: 'conflict' });
  });
});