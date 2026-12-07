import { randomUUID } from 'node:crypto';
import { AiClient, AiError, type AiCall } from '../ai/client.js';
import { listNotifications, registerConsultation, type Notification, type RegisterBody } from '../ai/testing.js';
import {
  closeConsultation,
  getPhysicianSummary,
  getStatus,
  postMeasurement,
  postMessage,
  postSummaryConfirmation,
  startConsultation,
  type MessageBody,
  type SummaryBody,
} from '../ai/v1.js';
import {
  buildInitialMeasurements,
  buildMeasurementSubmission,
  type InitialMeasurements,
  type MeasurementSubmission,
  type ReadingInput,
} from '../measurements.js';
import { toView, type BoothView, type BoothViewError } from '../view.js';
import { applyAction, applyConfirmation, applyNotifications } from './apply.js';
import { appendLog, createSessionDir, findByConsultation, findInProgress, writeAudio, writeLive, writeSession } from './store.js';
import { emptyLive, emptySession, type LiveState, type SessionFile, type SessionRating, type Spoken } from './types.js';

export class BoothError extends Error {
  constructor(message: string, readonly retryable: boolean, readonly code = 'booth') {
    super(message);
  }
}

export type CreateInput = {
  confirmedBy: string;
  age: number;
  sex: SessionFile['patient']['sex'];
  pregnancyStatus: SessionFile['patient']['pregnancy_status'];
  speechLanguage: string;
  readings: ReadingInput[];
};

export type AnswerInput = {
  text: string;
  mode: 'voice' | 'typed';
  sttRaw: string | null;
  speechLanguage: string | null;
  audioBase64: string | null;
};

export type ReadingsInput = {
  readings: ReadingInput[];
  failureReason: string | null;
};

export type FinishInput = {
  accuracy: number | null;
  missing: string;
  wrong: string;
  notes: string;
  ratedBy: string;
  skip: boolean;
};

export type CloseReason = 'patient_exit' | 'consent_withdrawn' | 'staff_terminated';

type OpenSession = { folder: string; session: SessionFile; live: LiveState };

type Draft = {
  mode: 'voice' | 'typed';
  sttRaw: string | null;
  speechLanguage: string | null;
  audioFile: string | null;
};

type ServiceOptions = {
  sessionsDir: string;
  aiBaseUrl: string;
  token: string;
  mode: 'demo' | 'model';
  profile: string | null;
  fetchImpl?: typeof fetch;
};

const SEXES = new Set<CreateInput['sex']>(['F', 'M', 'other', 'unknown']);
const PREGNANCIES = new Set<CreateInput['pregnancyStatus']>(['not_pregnant', 'pregnant', 'not_applicable', 'prefer_not_to_say']);
const ACCURACY = new Set([1, 2, 3, 4, 5]);

function stamp() {
  return new Date().toISOString();
}

function asRecord(value: unknown): Record<string, unknown> {
  if (value && typeof value === 'object' && !Array.isArray(value)) return value as Record<string, unknown>;
  throw new Error(`Unknown AI action: ${String(value)}`);
}

function statusName(payload: unknown) {
  if (payload && typeof payload === 'object' && 'status' in payload) return String((payload as { status: unknown }).status ?? '');
  return '';
}

function physicianText(payload: unknown) {
  if (!payload || typeof payload !== 'object' || !('physician_summary_text' in payload)) return '';
  const text = (payload as { physician_summary_text: unknown }).physician_summary_text;
  return typeof text === 'string' ? text : '';
}

function asNotices(payload: unknown): Notification[] {
  if (Array.isArray(payload)) return payload as Notification[];
  if (payload && typeof payload === 'object' && Array.isArray((payload as { notifications?: unknown }).notifications)) {
    return (payload as { notifications: Notification[] }).notifications;
  }
  return [];
}

function whereFor(kind: string) {
  if (kind === 'register' || kind === 'start' || kind === 'message' || kind === 'measurement' || kind === 'summary' || kind === 'close') return kind;
  return 'message';
}

function isPhysicianSummaryNotReady(error: unknown) {
  if (!(error instanceof AiError)) return false;
  if (error.status === 404) return true;
  if (error.status === 409 && (error.code === 'SUMMARY_NOT_READY' || error.code === 'SUMMARY_NOT_CONFIRMED')) return true;
  return false;
}

function readDraft(call: AiCall): Draft {
  const draft = (call as AiCall & { draft?: Draft }).draft;
  return draft ?? { mode: 'typed', sttRaw: null, speechLanguage: null, audioFile: null };
}

function spoken(draft: Draft, sentText: string, sentAt: string): Spoken {
  const stt = draft.mode === 'voice' ? draft.sttRaw : null;
  return {
    mode: draft.mode,
    stt_raw_text: stt,
    sent_text: sentText,
    edited: stt !== null && stt.trim() !== sentText.trim(),
    audio_file: draft.mode === 'voice' ? draft.audioFile : null,
    speech_language: draft.mode === 'voice' ? draft.speechLanguage : null,
    sent_at: sentAt,
  };
}

function replay(call: AiCall) {
  return { key: call.key, requestId: call.requestId };
}

function aiPath(...parts: string[]) {
  return `/${parts.join('/')}`;
}

function validateCreate(input: CreateInput) {
  if (!input.confirmedBy || !input.confirmedBy.trim()) {
    throw new BoothError('Enter who confirmed consent.', false, 'validation');
  }
  if (!Number.isInteger(input.age) || input.age < 0 || input.age > 130) {
    throw new BoothError('Age must be a whole number from 0 to 130.', false, 'validation');
  }
  if (!SEXES.has(input.sex)) throw new BoothError('Sex must be F, M, other, or unknown.', false, 'validation');
  if (!PREGNANCIES.has(input.pregnancyStatus)) throw new BoothError('Pregnancy status is not valid.', false, 'validation');
  if (input.sex === 'M' && input.pregnancyStatus !== 'not_applicable') {
    throw new BoothError('Pregnancy status is not applicable when sex is M.', false, 'validation');
  }
}

export class ConsultationService {
  private readonly clients = new Map<string, AiClient>();

  constructor(private readonly options: ServiceOptions) {}

  async create(input: CreateInput): Promise<BoothView> {
    validateCreate(input);
    const at = stamp();
    const readings = (input.readings ?? []).map(item => ({ metric: item.metric, value: String(item.value ?? '') }));
    let initial: InitialMeasurements | null = null;
    try {
      initial = buildInitialMeasurements(readings, at, randomUUID);
    } catch (error) {
      throw new BoothError(error instanceof Error ? error.message : 'Readings are not valid.', false, 'validation');
    }
    const consultationId = randomUUID();
    const session = emptySession({
      consultationId,
      now: at,
      confirmedBy: input.confirmedBy.trim(),
      age: input.age,
      sex: input.sex,
      pregnancyStatus: input.pregnancyStatus,
      baseUrl: this.options.aiBaseUrl,
      mode: this.options.mode,
      profile: this.options.profile,
      initialReadings: (initial?.measurements ?? [])
        .filter(item => typeof item.value === 'number')
        .map(item => ({ metric: item.metric, value: item.value as number, unit: item.unit })),
    });
    const open: OpenSession = {
      folder: createSessionDir(this.options.sessionsDir, consultationId, new Date()),
      session,
      live: emptyLive(input.speechLanguage.trim() || 'en-US'),
    };
    const body: RegisterBody = {
      consultation_id: consultationId,
      age: input.age,
      sex: input.sex,
      pregnancy_status: input.pregnancyStatus,
      initial_measurements: initial,
    };
    const call = this.stage(open, 'register', aiPath('testing', 'api', 'consultations'), body);
    return this.post(open, call, 'register');
  }

  async answer(consultationId: string, input: AnswerInput): Promise<BoothView> {
    const open = this.load(consultationId);
    const text = input.text.trim();
    if (!text) throw new BoothError('Enter an answer before sending.', false, 'validation');
    const turn = [...open.session.turns].reverse().find(item => item.answer === null);
    if (!turn) throw new BoothError('There is no question to answer.', false);
    const body: MessageBody = {
      message_id: randomUUID(),
      reply_to_question_id: turn.question_id,
      text,
      occurred_at: stamp(),
    };
    const draft = this.prepareVoice(open, input, `audio/answer-${String(turn.index).padStart(2, '0')}.webm`);
    const call = this.stage(open, 'message', aiPath('v1', 'consultations', encodeURIComponent(consultationId), 'messages'), body, draft);
    return this.post(open, call, 'message');
  }

  async summaryReply(consultationId: string, input: AnswerInput): Promise<BoothView> {
    const open = this.load(consultationId);
    const text = input.text.trim();
    if (!text) throw new BoothError('Enter an answer before sending.', false, 'validation');
    const latest = open.session.patient_summary.versions.at(-1);
    if (!latest) throw new BoothError('There is no summary to review.', false);
    const body: SummaryBody = {
      message_id: randomUUID(),
      summary_id: latest.summary_id,
      summary_version: latest.version,
      text,
      occurred_at: stamp(),
    };
    const number = String(open.session.patient_summary.replies.length + 1).padStart(2, '0');
    const draft = this.prepareVoice(open, input, `audio/summary-reply-${number}.webm`);
    const call = this.stage(open, 'summary', aiPath('v1', 'consultations', encodeURIComponent(consultationId), 'summary-confirmations'), body, draft);
    return this.post(open, call, 'summary');
  }

  async submitReadings(consultationId: string, input: ReadingsInput): Promise<BoothView> {
    const open = this.load(consultationId);
    const task = open.live.activeTask;
    if (!task) throw new BoothError('There is no measurement to submit.', false);
    let submission: MeasurementSubmission;
    try {
      submission = buildMeasurementSubmission(task, input.readings, input.failureReason, stamp(), randomUUID);
    } catch (error) {
      throw new BoothError(error instanceof Error ? error.message : 'Readings are not valid.', false, 'validation');
    }
    const call = this.stage(open, 'measurement', aiPath('v1', 'consultations', encodeURIComponent(consultationId), 'measurements'), submission);
    return this.post(open, call, 'measurement');
  }

  async tick(consultationId: string): Promise<BoothView> {
    const open = this.load(consultationId);
    const client = this.clientFor(open.folder);
    try {
      const name = statusName(await getStatus(client, consultationId));
      const at = stamp();
      if (name === 'summary_pending_confirmation' || name === 'completed' || name === 'escalated') {
        applyNotifications(open.session, open.live, asNotices(await listNotifications(client, consultationId)), at);
      }
      if (name === 'completed' || name === 'escalated') {
        try {
          const summary = await getPhysicianSummary(client, consultationId);
          open.session.physician_summary = { received_at: stamp(), text: physicianText(summary) };
          open.live.waitingFor = null;
        } catch (error) {
          if (!isPhysicianSummaryNotReady(error)) throw error;
        }
      }
      this.save(open);
      return this.present(open);
    } catch (error) {
      if (error instanceof BoothError) throw error;
      return this.fail(open, 'status', error);
    }
  }

  async retry(consultationId: string): Promise<BoothView> {
    const open = this.load(consultationId);
    const pending = open.live.pendingCall;
    if (!pending) throw new BoothError('There is nothing to retry.', false);
    return this.post(open, pending, whereFor(pending.kind));
  }

  async close(consultationId: string, reason: CloseReason): Promise<BoothView> {
    const open = this.load(consultationId);
    const call = this.stage(open, 'close', aiPath('v1', 'consultations', encodeURIComponent(consultationId), 'close'), { reason });
    return this.post(open, call, 'close');
  }

  async finish(consultationId: string, input: FinishInput): Promise<BoothView> {
    const open = this.load(consultationId);
    if (!open.session.physician_summary) throw new BoothError('The physician summary is not ready yet.', false);
    if (input.skip) {
      if (!open.live.reminderShown) {
        open.live.reminderShown = true;
        this.save(open);
        throw new BoothError(
          'Rate this summary before the next patient. If you continue, the session is saved with no rating.',
          false,
          'rating_reminder',
        );
      }
      const at = stamp();
      open.session.rating = null;
      open.session.ended_at = at;
      open.session.end_state = open.session.alerts.length ? 'alert' : 'completed';
      this.save(open);
      return this.present(open);
    }
    if (!ACCURACY.has(input.accuracy ?? -1)) {
      throw new BoothError('Accuracy must be a whole number from 1 to 5.', false, 'validation');
    }
    const at = stamp();
    const rating: SessionRating = {
      accuracy: input.accuracy as number,
      missing: input.missing ?? '',
      wrong: input.wrong ?? '',
      notes: input.notes ?? '',
      rated_at: at,
    };
    const ratedBy = input.ratedBy?.trim();
    if (ratedBy) rating.rated_by = ratedBy;
    open.session.rating = rating;
    open.session.ended_at = at;
    open.session.end_state = open.session.alerts.length ? 'alert' : 'completed';
    this.save(open);
    return this.present(open);
  }

  current(): BoothView {
    return this.present(findInProgress(this.options.sessionsDir));
  }

  private async post(open: OpenSession, call: AiCall, where: string): Promise<BoothView> {
    try {
      const response = await this.dispatch(open, call);
      if (call.kind === 'register') return await this.startAfterRegister(open);
      return this.applySuccess(open, call, response);
    } catch (error) {
      if (!(error instanceof AiError)) throw error;
      if (error.status === 409) return this.conflict(open, where, error);
      return this.fail(open, where, error);
    }
  }

  private async startAfterRegister(open: OpenSession): Promise<BoothView> {
    open.session.end_state = 'in_progress';
    open.session.ended_at = null;
    const body = { consultation_id: open.session.consultation_id };
    const call = this.stage(open, 'start', aiPath('v1', 'consultations'), body);
    try {
      const response = await this.dispatch(open, call);
      return this.applySuccess(open, call, response);
    } catch (error) {
      if (!(error instanceof AiError)) throw error;
      if (error.status === 409) return this.conflict(open, 'start', error);
      return this.fail(open, 'start', error);
    }
  }

  private applySuccess(open: OpenSession, call: AiCall, response: unknown): BoothView {
    const at = stamp();
    if (call.kind === 'start' || call.kind === 'message' || call.kind === 'measurement') {
      if (call.kind === 'message') this.writeAnswer(open, call);
      if (call.kind === 'measurement') this.writeReadings(open, call, at);
      applyAction(open.session, open.live, asRecord(response), at);
    } else if (call.kind === 'summary') {
      this.writeSummaryReply(open, call);
      applyConfirmation(open.session, open.live, asRecord(response), at);
    } else if (call.kind === 'close') {
      open.session.end_state = 'stopped';
      open.session.ended_at = at;
    } else {
      throw new BoothError('There is nothing to retry.', false);
    }
    open.live.pendingCall = null;
    this.save(open);
    return this.present(open);
  }

  private async dispatch(open: OpenSession, call: AiCall) {
    const client = this.clientFor(open.folder);
    const id = open.session.consultation_id;
    const again = replay(call);
    if (call.kind === 'register') return registerConsultation(client, call.body as RegisterBody, again);
    if (call.kind === 'start') return startConsultation(client, id, again);
    if (call.kind === 'message') return postMessage(client, id, call.body as MessageBody, again);
    if (call.kind === 'measurement') return postMeasurement(client, id, call.body as MeasurementSubmission, again);
    if (call.kind === 'summary') return postSummaryConfirmation(client, id, call.body as SummaryBody, again);
    if (call.kind === 'close') return closeConsultation(client, id, (call.body as { reason: CloseReason }).reason, again);
    throw new BoothError('There is nothing to retry.', false);
  }

  private writeAnswer(open: OpenSession, call: AiCall) {
    const body = call.body as MessageBody;
    const turn = open.session.turns.find(item => item.question_id === body.reply_to_question_id && item.answer === null)
      ?? [...open.session.turns].reverse().find(item => item.answer === null);
    if (!turn) throw new BoothError('There is no question to answer.', false);
    turn.answer = spoken(readDraft(call), body.text, body.occurred_at);
  }

  private writeSummaryReply(open: OpenSession, call: AiCall) {
    const body = call.body as SummaryBody;
    open.session.patient_summary.replies.push({
      ...spoken(readDraft(call), body.text, body.occurred_at),
      summary_version: body.summary_version,
    });
  }

  private writeReadings(open: OpenSession, call: AiCall, at: string) {
    const body = call.body as MeasurementSubmission;
    const request = open.session.reading_requests.find(item => item.request_id === body.mearsument_request_id);
    if (!request) throw new BoothError('That measurement request is not on this session.', false);
    request.outcome = body.outcome;
    request.failure_reason = body.failure_reason;
    request.submitted_at = at;
    request.submitted = body.measurements
      .filter(item => typeof item.value === 'number')
      .map(item => ({ metric: item.metric, value: item.value as number, unit: item.unit }));
  }

  private prepareVoice(open: OpenSession, input: AnswerInput, relative: string): Draft {
    if (input.mode !== 'voice') return { mode: 'typed', sttRaw: null, speechLanguage: null, audioFile: null };
    const bytes = Buffer.from(input.audioBase64 ?? '', 'base64');
    if (bytes.length < 200) throw new BoothError('A voice clip must be at least 200 bytes.', false, 'validation');
    writeAudio(open.folder, relative, bytes);
    if (input.speechLanguage) open.live.speechLanguage = input.speechLanguage;
    return {
      mode: 'voice',
      sttRaw: input.sttRaw,
      speechLanguage: input.speechLanguage ?? open.live.speechLanguage,
      audioFile: relative,
    };
  }

  private stage(open: OpenSession, kind: string, path: string, body: unknown, draft?: Draft): AiCall {
    const call: AiCall = { key: randomUUID(), requestId: randomUUID(), method: 'POST', path, body, kind };
    if (draft) Object.assign(call, { draft });
    open.live.pendingCall = call;
    this.save(open);
    return call;
  }

  private fail(open: OpenSession, where: string, error: unknown): BoothView {
    const ai = error instanceof AiError ? error : null;
    const message = error instanceof Error ? error.message : 'The AI service is not responding. Check that it is running, then try again.';
    const retryable = Boolean(ai?.retryable) && ai?.status !== 409;
    const at = stamp();
    if (where === 'register') {
      open.session.end_state = 'error';
      open.session.ended_at = at;
    }
    open.session.errors.push({ at, where, message });
    if (!retryable) open.live.pendingCall = null;
    this.save(open);
    return this.present(open, { message, retryable });
  }

  private conflict(open: OpenSession, where: string, error: AiError): BoothView {
    open.session.errors.push({ at: stamp(), where, message: error.message });
    open.live.pendingCall = null;
    this.save(open);
    return this.present(open, { message: error.message, retryable: false });
  }

  private load(consultationId: string): OpenSession {
    const found = findByConsultation(this.options.sessionsDir, consultationId);
    if (!found) throw new BoothError('This consultation is not open.', false);
    return found;
  }

  private save(open: OpenSession) {
    writeSession(open.folder, open.session);
    writeLive(open.folder, open.live);
  }

  private present(open: OpenSession | null, error: BoothViewError = null) {
    if (!open) return toView(null, null, this.options.mode, error);
    return toView(open.session, open.live, this.options.mode, error);
  }

  private clientFor(folder: string) {
    const existing = this.clients.get(folder);
    if (existing) return existing;
    const client = new AiClient({
      baseUrl: this.options.aiBaseUrl,
      token: this.options.token,
      fetchImpl: this.options.fetchImpl,
      onLog: entry => appendLog(folder, entry),
    });
    this.clients.set(folder, client);
    return client;
  }
}
