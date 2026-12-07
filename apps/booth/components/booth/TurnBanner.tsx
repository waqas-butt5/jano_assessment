import { AlertTriangle, Mic, Sparkles, Stethoscope } from 'lucide-react';
import { TURN_STYLE, TURN_TEXT } from '@/constants';
import { cn } from '@/lib/utils';
import type { TurnBannerProps } from '@/types';

const TURN_ICON = {
  patient: <Mic className="size-4 shrink-0 text-accent" aria-hidden="true" />,
  doctor: <Stethoscope className="size-4 shrink-0 text-primary" aria-hidden="true" />,
  ai: <Sparkles className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />,
  urgent: <AlertTriangle className="size-4 shrink-0 text-danger-surface" aria-hidden="true" />,
} as const;

export function TurnBanner({ turn }: TurnBannerProps) {
  return (
    <p
      role="status"
      aria-live="polite"
      className={cn(
        'flex items-center gap-2.5 rounded-lg border px-4 py-2.5 text-caption font-semibold tracking-wide sm:text-body-strong',
        TURN_STYLE[turn],
      )}
    >
      {TURN_ICON[turn]}
      <span>{TURN_TEXT[turn]}</span>
    </p>
  );
}
