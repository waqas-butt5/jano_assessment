'use client';

import { TurnBanner } from '@/components/TurnBanner';
import { Header } from '@/components/Header';
import { Conversation } from '@/components/phases/Conversation';
import { IntakeForm } from '@/components/phases/IntakeForm';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { useSession } from '@/lib/client/useSession';

export function BoothApp() {
  const { view, health, busy, start, retry, sendAnswer, stopSession, acknowledgeStop, speechLanguage } = useSession();
  const showStopSession = view.phase !== 'intake' && view.phase !== 'stopped';

  return (
    <>
      <Header
        mode={health?.mode ?? view.mode}
        aiUp={health?.ai === 'up'}
        showStopSession={showStopSession}
        onStop={(reason) => void stopSession(reason)}
      />
      <main className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-4 py-6 sm:px-8">
        <TurnBanner turn={view.turn} />
        {view.phase === 'intake' ? (
          <>
            <IntakeForm busy={busy} error={view.error?.message ?? null} onStart={(input) => void start(input)} />
            {view.error?.retryable ? (
              <Button
                type="button"
                variant="outline"
                className="min-h-11 self-start"
                disabled={busy}
                aria-describedby="session-error"
                onClick={() => void retry()}
              >
                Retry
              </Button>
            ) : null}
          </>
        ) : view.phase === 'stopped' ? (
          <Card className="space-y-4 p-6">
            <h1 className="text-2xl font-semibold">Session stopped</h1>
            <p>What was said so far has been saved.</p>
            <Button type="button" className="min-h-11" onClick={acknowledgeStop}>
              Next patient
            </Button>
          </Card>
        ) : view.phase === 'conversation' || view.phase === 'waiting' ? (
          <Conversation
            question={view.question}
            transcript={view.transcript}
            phase={view.phase}
            polling={view.polling}
            statusMessage={view.statusMessage}
            error={view.error}
            busy={busy}
            language={speechLanguage}
            onSend={(input) => void sendAnswer(input)}
            onRetry={() => void retry()}
          />
        ) : (
          <p>Session in progress</p>
        )}
      </main>
    </>
  );
}