'use client';

import { AlertCircle } from 'lucide-react';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import type { ErrorBannerProps } from '@/types';

export function ErrorBanner({
  id,
  message,
  retryable,
  busy = false,
  onRetry,
}: ErrorBannerProps) {
  return (
    <Alert id={id} variant="destructive" role="alert" className="rounded-xl border-destructive/30 bg-danger-tint text-danger-surface">
      <AlertDescription className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex min-w-0 items-start gap-2.5">
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <p className="text-body font-medium text-danger-surface">{message}</p>
        </div>
        {retryable && onRetry ? (
          <Button
            type="button"
            variant="outline"
            className="min-h-11 shrink-0 border-danger-surface/30 bg-card text-danger-surface hover:bg-card/90"
            disabled={busy}
            onClick={onRetry}
          >
            Retry
          </Button>
        ) : null}
      </AlertDescription>
    </Alert>
  );
}
