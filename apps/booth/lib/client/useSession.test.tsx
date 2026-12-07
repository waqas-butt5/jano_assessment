// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Conversation } from '@/components/phases/Conversation';
import { intakeView, type BoothView } from './types';
import { useSession } from './useSession';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const CONSULTATION_ID = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee';

function conversationView(speechLanguage = 'en-US'): BoothView {
  return {
    consultationId: CONSULTATION_ID,
    phase: 'conversation',
    turn: 'patient',
    mode: 'demo',
    question: {
      id: 'q-demo',
      text: 'Is there anything else you would like to add? (API demo)',
      number: 5,
    },
    transcript: [],
    measurement: null,
    alert: null,
    patientSummary: null,
    physicianSummaryText: null,
    statusMessage: null,
    error: null,
    polling: false,
    endState: 'in_progress',
    reminderShown: false,
    speechLanguage,
  };
}

function mockFetchForCurrent(current: BoothView) {
  const health = { ai: 'up' as const, mode: 'demo' as const, message: 'The AI service is ready.' };
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      if (url.includes('/api/health')) {
        return new Response(JSON.stringify(health), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      if (url.includes('/api/sessions/current')) {
        return new Response(JSON.stringify(current), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      throw new Error(`Unexpected fetch: ${url}`);
    }),
  );
}

function SessionHarness() {
  const { view, sessionReady, busy, retry, sendAnswer, speechLanguage } = useSession();

  if (!sessionReady) {
    return <p role="status">Loading session…</p>;
  }

  if (view.phase === 'conversation' && view.question) {
    return (
      <>
        <p data-testid="speech-lang">{speechLanguage}</p>
      <Conversation
        question={view.question}
        transcript={view.transcript}
        phase={view.phase}
        polling={view.polling}
        statusMessage={view.statusMessage}
        error={view.error}
        busy={busy}
        language={speechLanguage}
        onSend={() => void sendAnswer({ text: '', mode: 'typed', sttRaw: null, speechLanguage: null, audioBase64: null })}
        onRetry={() => void retry()}
      />
      </>
    );
  }

  if (view.phase === 'intake') {
    return <p>Nothing is recorded until consent is confirmed.</p>;
  }

  return null;
}

describe('useSession resume after refresh', () => {
  beforeEach(() => {
    vi.useRealTimers();
  });

  it('loads an in-progress conversation from GET /api/sessions/current on mount', async () => {
    mockFetchForCurrent(conversationView());
    render(<SessionHarness />);
    expect(
      await screen.findByRole('heading', {
        name: 'Is there anything else you would like to add? (API demo)',
      }),
    ).toBeInTheDocument();
  });

  it('uses speechLanguage from GET /api/sessions/current', async () => {
    mockFetchForCurrent(conversationView('fil-PH'));
    render(<SessionHarness />);
    await screen.findByRole('heading', { name: /anything else/i });
    expect(screen.getByTestId('speech-lang')).toHaveTextContent('fil-PH');
  });

  it('keeps intake when GET /api/sessions/current returns intake', async () => {
    mockFetchForCurrent(intakeView());
    render(<SessionHarness />);
    expect(await screen.findByText('Nothing is recorded until consent is confirmed.')).toBeInTheDocument();
  });

  it('classifies TimeoutError as a timeout and refreshes AI health status on failure', async () => {
    let healthCalls = 0;
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
        if (url.includes('/api/health')) {
          healthCalls += 1;
          const ai = healthCalls === 1 ? 'up' : 'down';
          return new Response(JSON.stringify({ ai, mode: 'demo', message: '' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.includes('/api/sessions/current')) {
          return new Response(JSON.stringify(conversationView()), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.includes('/answers')) {
          throw new DOMException('The operation timed out.', 'TimeoutError');
        }
        throw new Error(`Unexpected fetch: ${url}`);
      }),
    );

    function TimeoutHarness() {
      const { view, health, sessionReady, sendAnswer } = useSession();
      if (!sessionReady) return null;
      return (
        <div>
          <span data-testid="ai-state">{health?.ai ?? 'unknown'}</span>
          {view.error ? <p role="alert">{view.error.message}</p> : null}
          <button
            type="button"
            onClick={() =>
              void sendAnswer({
                text: 'hello',
                mode: 'typed',
                sttRaw: null,
                speechLanguage: null,
                audioBase64: null,
              }).catch(() => {})
            }
          >
            Trigger send
          </button>
        </div>
      );
    }

    render(<TimeoutHarness />);
    expect(await screen.findByTestId('ai-state')).toHaveTextContent('up');
    await userEvent.click(screen.getByRole('button', { name: 'Trigger send' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The booth did not answer in time. Try again.');
    await waitFor(() => expect(screen.getByTestId('ai-state')).toHaveTextContent('down'));
  });
});