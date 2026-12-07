'use client';

import { useEffect, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { WaitingPanel } from '@/components/booth/WaitingPanel';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { SLOW_POLL_THRESHOLD_MS } from '@/constants';
import type { AlertScreenProps } from '@/types';

export function AlertScreen({
  alert,
  physicianSummaryText,
  statusMessage,
  polling,
  error,
  busy = false,
  onRetry,
  onOpenSummary,
}: AlertScreenProps) {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (!polling || physicianSummaryText) {
      setSlow(false);
      return;
    }
    const timer = window.setTimeout(() => setSlow(true), SLOW_POLL_THRESHOLD_MS);
    return () => window.clearTimeout(timer);
  }, [polling, physicianSummaryText]);

  return (
    <div className="flex flex-col gap-6">
      <section className="rounded-xl bg-danger-surface px-6 py-10 text-destructive-foreground shadow-sm sm:px-12 sm:py-14">
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
          <div className="flex items-center gap-3">
            <AlertTriangle className="size-9 shrink-0" aria-hidden="true" />
            <p className="text-body-strong uppercase tracking-wider">
              Urgent alert · <span>Level {alert.level}</span>
            </p>
          </div>
          <h1 className="text-display leading-tight sm:text-4xl">Stop and attend to the patient.</h1>
          <div className="flex flex-col gap-2 rounded-xl bg-card px-6 py-5 text-foreground shadow-sm">
            <span className="text-caption font-semibold text-danger-surface">Reason given by the AI</span>
            <div role="alert" className="text-lg leading-relaxed text-foreground">
              {alert.message}
            </div>
          </div>
          <p className="text-body leading-relaxed text-danger-tint">
            The conversation is paused and everything so far is saved. The AI prepares the physician summary without waiting for the patient to confirm it.
          </p>
          {physicianSummaryText !== null && onOpenSummary ? (
            <div className="flex flex-wrap items-center gap-3 pt-2">
              <Button
                type="button"
                size="lg"
                className="min-h-12 rounded-[10px] bg-card px-6 font-semibold text-danger-surface hover:bg-card/90"
                onClick={onOpenSummary}
              >
                Open physician summary
              </Button>
            </div>
          ) : null}
        </div>
      </section>
      {error ? (
        <ErrorBanner
          id="session-error"
          message={error.message}
          retryable={error.retryable}
          busy={busy}
          onRetry={onRetry}
        />
      ) : null}
      {physicianSummaryText === null ? <WaitingPanel message={statusMessage} slow={slow} /> : null}
    </div>
  );
}
