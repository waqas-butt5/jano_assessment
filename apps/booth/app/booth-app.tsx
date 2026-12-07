'use client';

import { TurnBanner } from '@/components/TurnBanner';
import { Header } from '@/components/Header';
import { IntakeForm } from '@/components/phases/IntakeForm';
import { Button } from '@/components/ui/button';
import { useSession } from '@/lib/client/useSession';

export function BoothApp() {
  const { view, health, busy, start, retry } = useSession();
  return (
    <>
      <Header mode={health?.mode ?? view.mode} aiUp={health?.ai === 'up'} />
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
        ) : (
          <p>Session in progress</p>
        )}
      </main>
    </>
  );
}
