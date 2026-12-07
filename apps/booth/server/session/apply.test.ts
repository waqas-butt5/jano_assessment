import { describe, expect, it } from 'vitest';
import { applyAction, applyConfirmation, applyNotifications } from './apply.js';
import { toView } from '../view.js';
import { emptyLive, emptySession } from './types.js';

function fixture() {
  const session = emptySession({
    consultationId: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
    now: '2026-12-07T08:00:00.000Z',
    confirmedBy: 'Dr. Reyes',
    age: 34,
    sex: 'F',
    pregnancyStatus: 'not_pregnant',
    baseUrl: 'http://127.0.0.1:8000',
    mode: 'demo',
    profile: null,
    initialReadings: [],
  });
  return { session, live: emptyLive('en-US') };
}

describe('applyAction', () => {
  it('stores the AI question as the next unanswered turn', () => {
    const { session, live } = fixture();
    applyAction(session, live, { action: 'ask_question', question_id: 'q-1', question: 'Please describe the health concern you would like to discuss today. (API demo)' }, '2026-12-07T08:00:01.000Z');
    expect(session.turns).toEqual([{ index: 1, question_id: 'q-1', question_text: 'Please describe the health concern you would like to discuss today. (API demo)', asked_at: '2026-12-07T08:00:01.000Z', answer: null }]);
  });

  it('keeps the legacy measurement request id and leaves the outcome pending', () => {
    const { session, live } = fixture();
    applyAction(session, live, { action: 'request_measurement', mearsument_request_id: 'dddddddd-dddd-4ddd-8ddd-dddddddddddd', metrics: ['bp_systolic', 'bp_diastolic'], reason: 'Need a current blood pressure.', repeat_of_request_id: null, status: 'waiting_measurement' }, '2026-12-07T08:00:01.000Z');
    expect(session.reading_requests[0]).toMatchObject({ request_id: 'dddddddd-dddd-4ddd-8ddd-dddddddddddd', outcome: 'pending', reason: 'Need a current blood pressure.' });
  });

  it('saves an alert message as reason and does not end the session yet', () => {
    const { session, live } = fixture();
    applyAction(session, live, { action: 'enter_alert', message: 'Stop and attend to the patient.', level: 'L4' }, '2026-12-07T08:00:01.000Z');
    expect(session.alerts).toEqual([{ at: '2026-12-07T08:00:01.000Z', level: 'L4', reason: 'Stop and attend to the patient.' }]);
    expect(session.end_state).toBe('in_progress');
    expect(live.waitingFor).toBe('physician_summary');
    expect(toView(session, live, 'demo', null)).toMatchObject({ phase: 'alert', turn: 'urgent', polling: true });
  });

  it('waits for a patient summary, then a corrected version, then confirmation', () => {
    const { session, live } = fixture();
    applyAction(session, live, { action: 'generate_summary', message: 'The consultation summary is being prepared.' }, '2026-12-07T08:00:01.000Z');
    expect(live.waitingFor).toBe('patient_summary');
    applyNotifications(session, live, [{ endpoint: 'summary-previews', payload: { sequence: 2, summary_id: 's-1', summary_version: 1, patient_confirmation_text: 'Cough for three days.' } }], '2026-12-07T08:00:02.000Z');
    applyNotifications(session, live, [{ endpoint: 'summary-previews', payload: { sequence: 2, summary_id: 's-1', summary_version: 1, patient_confirmation_text: 'Cough for three days.' } }], '2026-12-07T08:00:03.000Z');
    expect(session.patient_summary.versions).toHaveLength(1);
    applyConfirmation(session, live, { decision: 'request_changes' }, '2026-12-07T08:00:04.000Z');
    expect(session.patient_summary.confirmed_at).toBeNull();
    applyConfirmation(session, live, { decision: 'confirm' }, '2026-12-07T08:00:05.000Z');
    expect(session.patient_summary.confirmed_at).toBe('2026-12-07T08:00:05.000Z');
  });
});
