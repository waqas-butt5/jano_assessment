import { BrandLockup } from '@/components/layout/BrandLockup';
import { SessionMeta } from '@/components/layout/SessionMeta';
import { StepProgress } from '@/components/layout/StepProgress';
import type { HeaderProps } from '@/types';

export function Header({
  phase,
  mode,
  aiDown,
  savedNotice,
  showStopSession,
  stopDisabled,
  onStop,
}: HeaderProps) {
  return (
    <header role="banner" className="app-shell-header">
      <div className="app-shell-header-inner">
        <BrandLockup />
        {phase !== undefined && phase !== 'stopped' ? <StepProgress phase={phase} className="order-3 w-full sm:order-none sm:w-auto" /> : null}
        <SessionMeta
          mode={mode}
          aiDown={aiDown}
          savedNotice={savedNotice}
          showStopSession={showStopSession}
          stopDisabled={stopDisabled}
          onStop={onStop}
        />
      </div>
    </header>
  );
}
