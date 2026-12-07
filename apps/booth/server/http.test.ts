import { existsSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import type { BoothConfig } from './config.js';
import { dispatch } from './http.js';

const QUESTION = 'Please describe the health concern you would like to discuss today. (API demo)';
const QUESTION_ID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const ROUTES: { file: string; method: 'GET' | 'POST' }[] = [
  { file: 'app/api/health/route.ts', method: 'GET' },
  { file: 'app/api/sessions/route.ts', method: 'POST' },
  { file: 'app/api/sessions/current/route.ts', method: 'GET' },
  { file: 'app/api/sessions/[id]/answers/route.ts', method: 'POST' },
  { file: 'app/api/sessions/[id]/measurements/route.ts', method: 'POST' },
  { file: 'app/api/sessions/[id]/summary-replies/route.ts', method: 'POST' },
  { file: 'app/api/sessions/[id]/close/route.ts', method: 'POST' },
  { file: 'app/api/sessions/[id]/finish/route.ts', method: 'POST' },
  { file: 'app/api/sessions/[id]/retry/route.ts', method: 'POST' },
  { file: 'app/api/sessions/[id]/tick/route.ts', method: 'POST' },
];

type Seen = { url: string; method: string; headers: Headers };

function config(sessionsDir: string, token = ''): BoothConfig {
  return {
    aiMode: 'demo',
    aiProfile: null,
    aiBaseUrl: 'http://127.0.0.1:8000',
    aiServiceToken: token,
    appPort: 3000,
    sessionsDir,
  };
}

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
}

function fetchImplFor(seen: Seen[]) {
  return (async (url: string, init?: RequestInit) => {
    const target = String(url);
    const headers = new Headers(init?.headers);
    seen.push({ url: target, method: init?.method ?? 'GET', headers });
    if (target.endsWith('/health')) return jsonResponse(200, { status: 'ok' });
    if (target.includes('/testing/api/consultations')) {
      const body = init?.body ? JSON.parse(String(init.body)) as { consultation_id?: string } : {};
      return jsonResponse(200, { consultation_id: body.consultation_id });
    }
    if (target.includes('/v1/consultations')) {
      return jsonResponse(201, {
        action: 'ask_question',
        question_id: QUESTION_ID,
        question: QUESTION,
        status: 'interviewing',
      });
    }
    throw new Error(`Unexpected ${target}`);
  }) as typeof fetch;
}

function post(url: string, body: unknown) {
  return new Request(url, {
    method: 'POST',
    body: JSON.stringify(body),
    headers: { 'content-type': 'application/json' },
  });
}

function intake() {
  return {
    confirmedBy: 'Dr. Reyes',
    age: 34,
    sex: 'F',
    pregnancyStatus: 'not_pregnant',
    speechLanguage: 'en-US',
    readings: [],
  };
}

function filesUnder(dir: string): string[] {
  if (!existsSync(dir)) return [];
  const found: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) found.push(...filesUnder(full));
    else found.push(full);
  }
  return found;
}

describe('dispatch', () => {
  it('reports the AI ready when /health succeeds and sends no Authorization header', async () => {
    const sessionsDir = mkdtempSync(path.join(tmpdir(), 'booth-http-'));
    const seen: Seen[] = [];
    const response = await dispatch(new Request('http://127.0.0.1/api/health'), {
      config: config(sessionsDir, 'super-secret-token'),
      fetchImpl: fetchImplFor(seen),
    });
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ai: 'up', mode: 'demo', message: 'The AI service is ready.' });
    const health = seen.find(call => call.url.endsWith('/health'));
    expect(health?.url).toBe('http://127.0.0.1:8000/health');
    expect(health?.headers.get('authorization')).toBeNull();
    expect([...health!.headers].join(' ')).not.toContain('super-secret-token');
  });

  it('returns HTTP 200 with the down message when the AI health check throws', async () => {
    const sessionsDir = mkdtempSync(path.join(tmpdir(), 'booth-http-'));
    const fetchImpl = (async () => {
      throw new Error('connect ECONNREFUSED 127.0.0.1:8000');
    }) as typeof fetch;
    const response = await dispatch(new Request('http://127.0.0.1/api/health'), {
      config: config(sessionsDir),
      fetchImpl,
    });
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({
      ai: 'down',
      mode: 'demo',
      message: 'The AI service is not running.',
    });
  });

  it('returns HTTP 200 with the down message when the AI health check is not ok', async () => {
    const sessionsDir = mkdtempSync(path.join(tmpdir(), 'booth-http-'));
    const fetchImpl = (async () => jsonResponse(502, { status: 'down' })) as typeof fetch;
    const response = await dispatch(new Request('http://127.0.0.1/api/health'), {
      config: config(sessionsDir),
      fetchImpl,
    });
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({
      ai: 'down',
      mode: 'demo',
      message: 'The AI service is not running.',
    });
  });

  it('opens a consultation in the conversation phase', async () => {
    const sessionsDir = mkdtempSync(path.join(tmpdir(), 'booth-http-'));
    const seen: Seen[] = [];
    const response = await dispatch(post('http://127.0.0.1/api/sessions', intake()), {
      config: config(sessionsDir),
      fetchImpl: fetchImplFor(seen),
    });
    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.phase).toBe('conversation');
    expect(body.question.text).toBe(QUESTION);

    const current = await dispatch(new Request('http://127.0.0.1/api/sessions/current'), {
      config: config(sessionsDir),
      fetchImpl: fetchImplFor(seen),
    });
    expect(current.status).toBe(200);
    expect((await current.json()).consultationId).toBe(body.consultationId);
  });

  it('rejects pregnancy status for sex M without a stack', async () => {
    const sessionsDir = mkdtempSync(path.join(tmpdir(), 'booth-http-'));
    const response = await dispatch(post('http://127.0.0.1/api/sessions', {
      ...intake(),
      sex: 'M',
      pregnancyStatus: 'pregnant',
    }), {
      config: config(sessionsDir),
      fetchImpl: fetchImplFor([]),
    });
    expect(response.status).toBe(400);
    const body = await response.json();
    expect(body).toEqual({ error: { message: expect.stringMatching(/not applicable/i), retryable: false } });
    expect(JSON.stringify(body)).not.toContain('stack');
  });

  it('returns the rating reminder as 409', async () => {
    const sessionsDir = mkdtempSync(path.join(tmpdir(), 'booth-http-'));
    const seen: Seen[] = [];
    const created = await dispatch(post('http://127.0.0.1/api/sessions', intake()), {
      config: config(sessionsDir),
      fetchImpl: fetchImplFor(seen),
    });
    const view = await created.json();
    const folder = readdirSync(sessionsDir).find(name => name.endsWith(view.consultationId));
    expect(folder).toBeTruthy();
    const sessionPath = path.join(sessionsDir, folder!, 'session.json');
    const session = JSON.parse(readFileSync(sessionPath, 'utf8'));
    session.physician_summary = { received_at: '2026-12-07T00:00:00.000Z', text: 'Chest pain.' };
    writeFileSync(sessionPath, JSON.stringify(session));

    const response = await dispatch(post(`http://127.0.0.1/api/sessions/${view.consultationId}/finish`, {
      accuracy: null,
      missing: '',
      wrong: '',
      notes: '',
      ratedBy: '',
      skip: true,
    }), {
      config: config(sessionsDir),
      fetchImpl: fetchImplFor(seen),
    });
    expect(response.status).toBe(409);
    const body = await response.json();
    expect(body).toEqual({
      error: {
        message: 'Rate this summary before the next patient. If you continue, the session is saved with no rating.',
        retryable: false,
        reminder: true,
      },
    });
    expect(JSON.stringify(body)).not.toContain('stack');
  });
});

describe('server fence', () => {
  it('keeps components and lib/client free of server imports and the AI token', () => {
    const roots = [path.join(ROOT, 'components'), path.join(ROOT, 'lib', 'client')];
    const text = roots.flatMap(filesUnder).map(file => readFileSync(file, 'utf8')).join('\n');
    expect(text).not.toContain('@/server');
    expect(text).not.toContain('AI_SERVICE_TOKEN');
  });

  it('forwards each route to dispatch without the token or a public AI URL', () => {
    for (const route of ROUTES) {
      const text = readFileSync(path.join(ROOT, route.file), 'utf8');
      expect(text).toContain("import { loadConfig } from '@/server/config';");
      expect(text).toContain("import { dispatch } from '@/server/http';");
      expect(text).toContain("export const runtime = 'nodejs';");
      expect(text).toContain(`export function ${route.method}(request: Request) {`);
      expect(text).toContain('return dispatch(request, { config: loadConfig(process.cwd()) });');
      expect(text).not.toContain('AI_SERVICE_TOKEN');
      expect(text).not.toContain('NEXT_PUBLIC_');
      expect(text).not.toContain('Authorization');
    }
  });
});
