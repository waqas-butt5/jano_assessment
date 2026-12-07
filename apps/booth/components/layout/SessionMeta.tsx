import { StopDialog } from '@/components/booth/StopDialog';
import { cn } from '@/lib/utils';
import type { SessionMetaProps } from '@/types';

export function SessionMeta({
  mode,
  aiDown,
  savedNotice,
  showStopSession,
  stopDisabled,
  onStop,
}: SessionMetaProps) {
  return (
    <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 sm:gap-2">
      {savedNotice ? (
        <p role="status" aria-live="polite" className="text-caption font-semibold text-primary">
          Session saved
        </p>
      ) : null}
      {aiDown ? (
        <span
          role="status"
          className={cn(
            'rounded-full border border-destructive/30 bg-destructive/10 px-3 py-1 text-caption font-medium text-destructive',
          )}
        >
          AI offline
        </span>
      ) : null}
      {showStopSession && onStop ? <StopDialog onStop={onStop} disabled={stopDisabled} /> : null}
      <span className="rounded-full bg-muted px-3 py-1 text-caption font-medium text-muted-foreground">
        {mode === 'demo' ? 'Demo mode' : 'Model mode'}
      </span>
    </div>
  );
}