import { cn } from '@/lib/utils';
import type { SectionPanelProps } from '@/types';

export function SectionPanel({
  title,
  description,
  children,
  className,
}: SectionPanelProps) {
  return (
    <section role="region" aria-label={title} className={cn('panel panel-padding flex flex-col gap-5', className)}>
      {title ? (
        <header className="flex flex-col gap-1">
          <h2 className="text-heading">{title}</h2>
          {description ? <p className="text-caption text-muted-foreground">{description}</p> : null}
        </header>
      ) : null}
      {children}
    </section>
  );
}