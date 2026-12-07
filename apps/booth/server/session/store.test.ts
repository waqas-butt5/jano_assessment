import { mkdtempSync, readFileSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { appendLog, createSessionDir, findInProgress, writeAudio, writeSession } from './store.js';
import { emptySession } from './types.js';

describe('session store', () => {
  it('names the folder with local time and the consultation id', () => {
    const root = mkdtempSync(path.join(tmpdir(), 'booth-sessions-'));
    const when = new Date(2026, 11, 7, 9, 8, 7);
    const folder = createSessionDir(root, 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', when);
    expect(path.basename(folder)).toBe('2026-12-07_090807_aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa');
    const session = emptySession({
      consultationId: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
      now: '2026-12-07T04:08:07.000Z',
      confirmedBy: 'Dr. Reyes',
      age: 34,
      sex: 'F',
      pregnancyStatus: 'not_pregnant',
      baseUrl: 'http://127.0.0.1:8000',
      mode: 'demo',
      profile: null,
      initialReadings: [{ metric: 'temperature_c', value: 37.8, unit: '°C' }],
    });
    writeSession(folder, session);
    appendLog(folder, { at: session.started_at, method: 'POST', path: '/v1/consultations', status: 201, ms: 4, request_id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb', request: { consultation_id: session.consultation_id }, response: { action: 'ask_question' } });
    writeAudio(folder, 'audio/answer-01.webm', Buffer.alloc(256, 1));
    expect(statSync(path.join(folder, 'audio/answer-01.webm')).size).toBe(256);
    expect(readFileSync(path.join(folder, 'api-log.jsonl'), 'utf8')).not.toMatch(/authorization/i);
    expect(findInProgress(root)?.session.consultation_id).toBe(session.consultation_id);
    expect(() => writeAudio(folder, 'audio/answer-02.webm', Buffer.alloc(10))).toThrow(/200/);
  });
});