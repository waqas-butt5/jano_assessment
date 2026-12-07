'use client';

import { AlertTriangle, RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';

export default function BoothErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="mx-auto flex min-h-[60vh] w-full max-w-lg items-center justify-center px-4 py-12">
      <section role="alert" className="panel panel-padding flex w-full flex-col gap-4 shadow-sm">
        <div className="flex items-center gap-3 text-danger-surface">
          <AlertTriangle className="size-6 shrink-0" aria-hidden="true" />
          <h1 className="text-title text-foreground">Something went wrong</h1>
        </div>
        <p className="text-body text-secondary-ink">
          Your saved session data on disk is safe. Reload this screen to continue.
        </p>
        {error.message ? (
          <p className="rounded-lg bg-muted px-3.5 py-2.5 text-caption text-muted-foreground">{error.message}</p>
        ) : null}
        <div className="pt-1">
          <Button type="button" className="min-h-11 gap-2" onClick={reset}>
            <RotateCcw className="size-4" aria-hidden="true" />
            Try again
          </Button>
        </div>
      </section>
    </div>
  );
}
