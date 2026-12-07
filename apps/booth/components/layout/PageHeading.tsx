import type { PageHeadingProps } from '@/types';

export function PageHeading({ title, description }: PageHeadingProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <h1 className="text-title tracking-tight">{title}</h1>
      {description ? <p className="text-body text-muted-foreground">{description}</p> : null}
    </div>
  );
}