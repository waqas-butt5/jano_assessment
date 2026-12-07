import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { findByConsultation } from './store.js';
import { ConsultationService } from './service.js';

const QUESTION = 'Please describe the health concern you would like to discuss today. (API demo)';
const QUESTION_ID = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';
const ALERT_ID = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc';
const SUMMARY_ID = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd';
const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..');

type Scripted = {
  url: string;
  body: Record<string, unknown> | null;
  headers: Headers;
};

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
}

function service(sessionsDir: string, fetchImpl: typeof fetch) {
  return new ConsultationService({
    sessionsDir,
    aiBaseUrl: 'http://127.0.0.1:8000',
    token: 'super-secret-token',
    mode: 'demo',
    profile: null,
    fetchImpl,
  });
}

function startInput() {
  return {
    confirmedBy: 'Dr. Reyes',
    age: 34,
    sex: 'F' as const,
    pregnancyStatus: 'not_pregnant' as const,
    speechLanguage: 'en-US',
    readings: [],
  };
}

function folderOf(sessionsDir: string) {
  const names = readdirSync(sessionsDir).filter(name => !name.startsWith('.'));
  return path.join(sessionsDir, names[0]);
}

function assertNoSecret(folder: string) {
  const sessionText = readFileSync(path.join(folder, 'session.json'), 'utf8');
  const logText = readFileSync(path.join(folder, 'api-log.jsonl'), 'utf8');
  expect(sessionText).not.toContain('super-secret-token');
  expect(sessionText).not.toContain('Authorization');
  expect(logText).not.toContain('super-secret-token');
  expect(logText).not.toContain('Authorization');
}

describe('ConsultationService', () => {
  it('retries a dropped answer with the same key, then rates an alert only after the reminder', async () => {
    const sessionsDir = mkdtempSync(path.join(tmpdir(), 'booth-consult-'));
    const calls: Scripted[] = [];
    let chestPainPosts = 0;
    let physicianSummaryGets = 0;
    const fetchImpl = (async (url: string, init?: RequestInit) => {
      const headers = new Headers(init?.headers);
      const body = init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : null;
      calls.push({ url: String(url), body, headers });
      if (String(url).endsWith('/testing/api/consultations')) {
        return jsonResponse(200, { consultation_id: body?.consultation_id });
      }
      if (String(url).endsWith('/v1/consultations')) {
        return jsonResponse(201, { action: 'ask_question', question_id: QUESTION_ID, question: QUESTION, status: 'interviewing' });
      }
      if (String(url).includes('/messages')) {
        if (body?.text === 'Chest pain' && chestPainPosts === 0) {
          chestPainPosts += 1;
          throw new Error('connect ECONNREFUSED 127.0.0.1:8000');
        }
        if (body?.text === '/alert') {
          return jsonResponse(200, {
            action: 'enter_alert',
            status: 'escalated',
            message: 'API demo alert; this is not a clinical assessment.',
            level: 'L4',
            alert_id: ALERT_ID,
          });
        }
        return jsonResponse(200, {
          action: 'ask_question',
          question_id: 'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee',
          question: 'Is there anything else you would like to add? (API demo)',
          status: 'interviewing',
        });
      }
      if (String(url).includes('/status')) return jsonResponse(200, { status: 'escalated' });
      if (String(url).includes('/testing/api/notifications')) return jsonResponse(200, []);
      if (String(url).includes('/physician_summary')) {
        physicianSummaryGets += 1;
        if (physicianSummaryGets === 1) {
          return jsonResponse(409, {
            error: { code: 'SUMMARY_NOT_READY', message: 'Physician summary is still being prepared.', retryable: false },
          });
        }
        return jsonResponse(200, { physician_summary_text: '## Patient profile\n\nChest pain.' });
      }
      throw new Error(`Unexpected ${url}`);
    }) as typeof fetch;

    const booth = service(sessionsDir, fetchImpl);
    const created = await booth.create(startInput());
    expect(created.phase).toBe('conversation');
    expect(created.question?.text).toBe(QUESTION);
    expect(created.turn).toBe('patient');

    const failed = await booth.answer(created.consultationId!, {
      text: 'Chest pain',
      mode: 'typed',
      sttRaw: null,
      speechLanguage: null,
      audioBase64: null,
    });
    expect(failed.error?.retryable).toBe(true);

    const retried = await booth.retry(created.consultationId!);
    const messageCalls = calls.filter(call => call.url.includes('/messages'));
    expect(messageCalls).toHaveLength(2);
    expect(messageCalls[1].headers.get('idempotency-key')).toBe(messageCalls[0].headers.get('idempotency-key'));
    expect(messageCalls[1].body?.text).toBe('Chest pain');
    expect(retried.phase).toBe('conversation');
    expect(retried.error).toBeNull();

    const alerted = await booth.answer(created.consultationId!, {
      text: '/alert',
      mode: 'typed',
      sttRaw: null,
      speechLanguage: null,
      audioBase64: null,
    });
    expect(alerted.phase).toBe('alert');
    expect(alerted.alert).toEqual({ level: 'L4', message: 'API demo alert; this is not a clinical assessment.' });

    const errorsBeforePoll = findByConsultation(sessionsDir, created.consultationId!)!.session.errors.length;
    const waiting = await booth.tick(created.consultationId!);
    expect(waiting.error).toBeNull();
    expect(waiting.phase).toBe('alert');
    expect(findByConsultation(sessionsDir, created.consultationId!)!.session.errors).toHaveLength(errorsBeforePoll);

    const reviewed = await booth.tick(created.consultationId!);
    expect(reviewed.phase).toBe('doctor_review');
    expect(reviewed.turn).toBe('doctor');
    expect(reviewed.physicianSummaryText).toBe('## Patient profile\n\nChest pain.');

    const empty = { accuracy: null, missing: '', wrong: '', notes: '', ratedBy: '', skip: true };
    await expect(booth.finish(created.consultationId!, empty)).rejects.toThrow(
      'Rate this summary before the next patient. If you continue, the session is saved with no rating.',
    );
    expect(findByConsultation(sessionsDir, created.consultationId!)?.session.end_state).toBe('in_progress');

    const skipped = await booth.finish(created.consultationId!, empty);
    const saved = findByConsultation(sessionsDir, created.consultationId!);
    expect(saved?.session.rating).toBeNull();
    expect(saved?.session.end_state).toBe('alert');
    expect(skipped.endState).toBe('alert');
    assertNoSecret(folderOf(sessionsDir));
  });

  it('saves a typed demo consultation that passes the session checker', async () => {
    const sessionsDir = mkdtempSync(path.join(tmpdir(), 'booth-rated-'));
    let statusCalls = 0;
    const fetchImpl = (async (url: string, init?: RequestInit) => {
      const body = init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : null;
      const target = String(url);
      if (target.endsWith('/testing/api/consultations')) return jsonResponse(200, { consultation_id: body?.consultation_id });
      if (target.endsWith('/v1/consultations')) {
        return jsonResponse(201, { action: 'ask_question', question_id: QUESTION_ID, question: QUESTION, status: 'interviewing' });
      }
      if (target.includes('/messages')) {
        return jsonResponse(200, { action: 'generate_summary', status: 'summary_generating', message: 'The consultation summary is being prepared.' });
      }
      if (target.includes('/status')) {
        statusCalls += 1;
        return jsonResponse(200, { status: statusCalls === 1 ? 'summary_pending_confirmation' : 'completed' });
      }
      if (target.includes('/testing/api/notifications')) {
        return jsonResponse(200, [{
          endpoint: 'summary-previews',
          payload: { sequence: 1, summary_id: SUMMARY_ID, summary_version: 1, patient_confirmation_text: 'Cough for three days.' },
        }]);
      }
      if (target.includes('/summary-confirmations')) {
        return jsonResponse(202, {
          decision: 'confirm',
          action: 'close_conversation',
          status: 'completed',
          summary_id: SUMMARY_ID,
          summary_version: 1,
          message: "Thank you. Please wait for the clinician to join.",
        });
      }
      if (target.includes('/physician_summary')) {
        return jsonResponse(200, { physician_summary_text: '## Patient profile\n\nCough for three days.' });
      }
      throw new Error(`Unexpected ${target}`);
    }) as typeof fetch;

    const booth = service(sessionsDir, fetchImpl);
    const created = await booth.create(startInput());
    const id = created.consultationId!;
    await booth.answer(id, { text: 'Cough for three days.', mode: 'typed', sttRaw: null, speechLanguage: null, audioBase64: null });
    const preview = await booth.tick(id);
    expect(preview.phase).toBe('patient_summary');
    expect(preview.patientSummary?.text).toBe('Cough for three days.');

    await booth.summaryReply(id, { text: "Yes, that's correct", mode: 'typed', sttRaw: null, speechLanguage: null, audioBase64: null });
    const reviewed = await booth.tick(id);
    expect(reviewed.phase).toBe('doctor_review');
    expect(reviewed.physicianSummaryText).toBe('## Patient profile\n\nCough for three days.');

    const finished = await booth.finish(id, { accuracy: 4, missing: '', wrong: '', notes: '', ratedBy: 'Dr. Reyes', skip: false });
    expect(finished.endState).toBe('completed');

    const folder = folderOf(sessionsDir);
    const saved = findByConsultation(sessionsDir, id);
    expect(saved?.session.consent.confirmed_at).toBe(saved?.session.started_at);
    expect(saved?.session.patient.pregnancy_status).toBe('not_pregnant');
    expect(saved?.session.turns[0].answer?.mode).toBe('typed');
    expect(saved?.session.turns[0].answer?.stt_raw_text).toBeNull();
    expect(readFileSync(path.join(folder, 'api-log.jsonl'), 'utf8')).toContain('/messages');
    assertNoSecret(folder);

    const checked = spawnSync('python3', ['apps/booth/tools/check_session.py', folder], { cwd: REPO_ROOT, encoding: 'utf8' });
    expect(checked.stdout).toContain('PASS');
    expect(checked.status).toBe(0);
  });

  it('returns intake when the AI service no longer has an in-progress consultation', async () => {
    const sessionsDir = mkdtempSync(path.join(tmpdir(), 'booth-orphan-'));
    const fetchImpl = (async (url: string, init?: RequestInit) => {
      const target = String(url);
      if (target.endsWith('/testing/api/consultations')) {
        return jsonResponse(200, { consultation_id: (JSON.parse(String(init?.body)) as { consultation_id: string }).consultation_id });
      }
      if (target.endsWith('/v1/consultations')) {
        return jsonResponse(201, { action: 'ask_question', question_id: QUESTION_ID, question: QUESTION, status: 'interviewing' });
      }
      if (target.includes('/status')) {
        return jsonResponse(404, { error: { code: 'NOT_FOUND', message: 'The consultation does not exist.', retryable: false } });
      }
      throw new Error(`Unexpected ${target}`);
    }) as typeof fetch;

    const booth = service(sessionsDir, fetchImpl);
    const created = await booth.create(startInput());
    const id = created.consultationId!;
    expect(created.phase).toBe('conversation');

    const current = await booth.current();
    expect(current.phase).toBe('intake');
    expect(current.consultationId).toBeNull();
    expect(current.error).toBeNull();

    const saved = findByConsultation(sessionsDir, id);
    expect(saved?.session.end_state).toBe('stopped');
  });
});
