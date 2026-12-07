import { StopDialog } from '@/components/StopDialog';
import { Badge } from '@/components/ui/badge';
import type { CloseReason } from '@/lib/client/types';

const STEPS = ['Intake', 'Conversation', 'Readings', 'Summary', 'Review'] as const;

export function Header({
  mode,
  aiUp,
  showStopSession,
  onStop,
}: {
  mode: 'demo' | 'model';
  aiUp: boolean;
  showStopSession?: boolean;
  onStop?: (reason: CloseReason) => void;
}) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-6 border-b bg-card px-8 py-4">
      <div className="flex flex-wrap items-center gap-6">
        <p className="text-lg font-semibold">Booth intake</p>
        <ol aria-label="Steps" className="flex flex-wrap items-center gap-2">
          {STEPS.map((step) => (
            <li key={step}>
              <Badge>{step}</Badge>
            </li>
          ))}
        </ol>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {showStopSession && onStop ? <StopDialog onStop={onStop} /> : null}
        <Badge variant="secondary">{mode === 'demo' ? 'Demo mode' : 'Model mode'}</Badge>
        <p className="text-sm text-muted-foreground">{aiUp ? 'AI service ready' : 'AI service unavailable'}</p>
      </div>
    </header>
  );
}
