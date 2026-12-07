import type { WaitingPanelProps } from '@/types';

export function WaitingPanel({ message, slow }: WaitingPanelProps) {
  return (
    <div role="status" aria-live="polite" className="panel panel-padding flex items-start gap-3.5 text-body text-muted-foreground">
      <span className="mt-1.5 flex shrink-0 items-center gap-1" aria-hidden="true">
        <span className="booth-dot size-2 rounded-full bg-primary" style={{ animationDelay: '0s' }} />
        <span className="booth-dot size-2 rounded-full bg-primary" style={{ animationDelay: '0.2s' }} />
        <span className="booth-dot size-2 rounded-full bg-primary" style={{ animationDelay: '0.4s' }} />
      </span>
      <div className="space-y-1">
        <p className="text-body-strong text-foreground">{message ?? 'The AI is working.'}</p>
        {slow ? <p className="text-caption text-muted-foreground">This can take up to a couple of minutes.</p> : null}
      </div>
    </div>
  );
}
