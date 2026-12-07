import { AiError } from './ai/client.js';
import type { BoothConfig } from './config.js';
import {
  BoothError,
  ConsultationService,
  type AnswerInput,
  type CloseReason,
  type CreateInput,
  type FinishInput,
  type ReadingsInput,
} from './session/service.js';

const READY = 'The AI service is ready.';
const DOWN = 'The AI service is not running.';

type Options = { config: BoothConfig; fetchImpl?: typeof fetch };

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  });
}

function failure(error: unknown) {
  if (error instanceof AiError && (error.status === 0 || error.status === 502 || error.status === 503 || error.status === 504)) {
    return json(503, { error: { message: error.message, retryable: true } });
  }
  if (error instanceof BoothError && error.code === 'rating_reminder') {
    return json(409, { error: { message: error.message, retryable: false, reminder: true } });
  }
  const message = error instanceof Error ? error.message : 'The request could not be completed.';
  const retryable = error instanceof BoothError || error instanceof AiError ? error.retryable : false;
  return json(400, { error: { message, retryable } });
}

function serviceFor(options: Options) {
  return new ConsultationService({
    sessionsDir: options.config.sessionsDir,
    aiBaseUrl: options.config.aiBaseUrl,
    token: options.config.aiServiceToken,
    mode: options.config.aiMode,
    profile: options.config.aiProfile,
    fetchImpl: options.fetchImpl,
  });
}

async function health(config: BoothConfig, fetchImpl?: typeof fetch) {
  const down = { ai: 'down' as const, mode: config.aiMode, message: DOWN };
  try {
    const response = await (fetchImpl ?? fetch)(`${config.aiBaseUrl}/health`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) return json(200, down);
    return json(200, { ai: 'up' as const, mode: config.aiMode, message: READY });
  } catch {
    return json(200, down);
  }
}

async function sessionAction(service: ConsultationService, id: string, action: string, request: Request) {
  if (action === 'retry') return json(200, await service.retry(id));
  if (action === 'tick') return json(200, await service.tick(id));
  const body: unknown = await request.json();
  if (action === 'answers') return json(200, await service.answer(id, body as AnswerInput));
  if (action === 'measurements') return json(200, await service.submitReadings(id, body as ReadingsInput));
  if (action === 'summary-replies') return json(200, await service.summaryReply(id, body as AnswerInput));
  if (action === 'close') return json(200, await service.close(id, (body as { reason: CloseReason }).reason));
  if (action === 'finish') return json(200, await service.finish(id, body as FinishInput));
  return json(404, { error: { message: 'Not found.', retryable: false } });
}

async function route(request: Request, options: Options) {
  const service = serviceFor(options);
  const pathname = new URL(request.url).pathname.replace(/\/$/, '') || '/';
  const method = request.method.toUpperCase();

  if (pathname === '/api/health') {
    if (method !== 'GET') return json(405, { error: { message: 'Method not allowed.', retryable: false } });
    return health(options.config, options.fetchImpl);
  }
  if (pathname === '/api/sessions/current') {
    if (method !== 'GET') return json(405, { error: { message: 'Method not allowed.', retryable: false } });
    return json(200, service.current());
  }
  if (pathname === '/api/sessions') {
    if (method !== 'POST') return json(405, { error: { message: 'Method not allowed.', retryable: false } });
    return json(200, await service.create(await request.json() as CreateInput));
  }

  const match = pathname.match(/^\/api\/sessions\/([^/]+)\/(answers|measurements|summary-replies|close|finish|retry|tick)$/);
  if (!match || method !== 'POST') {
    return json(match ? 405 : 404, { error: { message: match ? 'Method not allowed.' : 'Not found.', retryable: false } });
  }
  return sessionAction(service, decodeURIComponent(match[1]), match[2], request);
}

export function dispatch(request: Request, options: Options): Promise<Response> {
  return route(request, options).catch(failure);
}
