import { STEPS } from '@/constants';
import { cn } from '@/lib/utils';
import type { BoothPhase, StepProgressProps } from '@/types';

export { STEPS };

export function stepIndexForPhase(phase: BoothPhase | undefined): number | null {
  if (phase === undefined || phase === 'stopped') return null;
  if (phase === 'intake') return 0;
  if (phase === 'conversation' || phase === 'waiting' || phase === 'measurement') return 1;
  if (phase === 'alert' || phase === 'patient_summary') return 2;
  if (phase === 'doctor_review') return 3;
  return null;
}

export function StepProgress({ phase, className }: StepProgressProps) {
  const activeStep = stepIndexForPhase(phase);

  return (
    <nav
      aria-label="Session progress"
      className={cn('min-w-0 flex-1 px-0 sm:px-2', className)}
    >
      <ol className="m-0 flex min-w-0 list-none items-center gap-2 overflow-x-auto p-0 [-ms-overflow-style:none] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {STEPS.map((step, index) => {
          const isCurrent = activeStep === index;
          const isComplete = activeStep !== null && index < activeStep;
          const isUpcoming = activeStep !== null && index > activeStep;

          return (
            <li key={step}>
              <span
                aria-current={isCurrent ? 'step' : undefined}
                className={cn(
                  'inline-flex whitespace-nowrap rounded-full px-3 py-1.5 text-caption transition-colors',
                  isCurrent && 'bg-primary font-semibold text-primary-foreground',
                  isComplete && 'bg-secondary font-medium text-primary',
                  isUpcoming && 'font-medium text-muted-foreground',
                  activeStep === null && 'font-medium text-muted-foreground',
                )}
              >
                {index + 1} {step}
              </span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}