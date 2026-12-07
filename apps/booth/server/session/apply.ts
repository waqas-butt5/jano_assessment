import type { LiveState, SessionFile } from './types.js';

export function applyAction(session: SessionFile, live: LiveState, action: Record<string, unknown>, now: string) {
  if (action.action === 'ask_question') {
    session.turns.push({
      index: session.turns.length + 1,
      question_id: String(action.question_id),
      question_text: String(action.question),
      asked_at: now,
      answer: null,
    });
    live.waitingFor = null;
    live.activeTask = null;
    live.statusMessage = null;
    return;
  }
  if (action.action === 'request_measurement') {
    const requestId = String(action.mearsument_request_id);
    session.reading_requests.push({
      request_id: requestId,
      requested_at: now,
      reason: String(action.reason ?? ''),
      metrics: Array.isArray(action.metrics) ? action.metrics.map(String) : [],
      outcome: 'pending',
      submitted: [],
      failure_reason: null,
      submitted_at: null,
    });
    live.activeTask = {
      mearsument_request_id: requestId,
      metrics: Array.isArray(action.metrics) ? action.metrics.map(String) : [],
      reason: String(action.reason ?? ''),
      repeat_measurement_ids: (action.repeat_measurement_ids as Record<string, string> | null) ?? null,
    };
    live.waitingFor = null;
    live.statusMessage = null;
    return;
  }
  if (action.action === 'enter_alert') {
    session.alerts.push({ at: now, level: String(action.level ?? ''), reason: String(action.message ?? '') });
    live.waitingFor = 'physician_summary';
    live.statusMessage = String(action.message ?? '');
    live.activeTask = null;
    return;
  }
  if (action.action === 'generate_summary') {
    live.waitingFor = 'patient_summary';
    live.statusMessage = action.message ? String(action.message) : null;
    live.activeTask = null;
    return;
  }
  throw new Error(`Unknown AI action: ${String(action.action)}`);
}

export function applyConfirmation(session: SessionFile, live: LiveState, body: Record<string, unknown>, now: string) {
  if (body.decision === 'confirm') {
    session.patient_summary.confirmed_at = now;
    live.waitingFor = 'physician_summary';
    live.clarifyMessage = null;
    live.statusMessage = body.message ? String(body.message) : null;
    return;
  }
  if (body.decision === 'request_changes') {
    live.waitingFor = 'patient_summary';
    live.clarifyMessage = null;
    live.statusMessage = body.message ? String(body.message) : null;
    return;
  }
  if (body.decision === 'clarify') {
    live.waitingFor = null;
    live.clarifyMessage = String(body.message ?? '');
    return;
  }
  throw new Error(`Unknown summary decision: ${String(body.decision)}`);
}

export function applyNotifications(session: SessionFile, live: LiveState, notices: { endpoint: string; payload: { sequence?: number; summary_id?: string; summary_version?: number; patient_confirmation_text?: string } }[], now: string) {
  const ordered = [...notices].sort((a, b) => (a.payload.sequence ?? 0) - (b.payload.sequence ?? 0));
  for (const notice of ordered) {
    const sequence = notice.payload.sequence ?? 0;
    if (sequence <= live.seenSequence) continue;
    live.seenSequence = sequence;
    if (notice.endpoint !== 'summary-previews') continue;
    const version = Number(notice.payload.summary_version);
    if (session.patient_summary.versions.some(item => item.version === version)) continue;
    session.patient_summary.versions.push({
      summary_id: String(notice.payload.summary_id),
      version,
      received_at: now,
      text: String(notice.payload.patient_confirmation_text ?? ''),
    });
    if (live.waitingFor === 'patient_summary') live.waitingFor = null;
  }
}
