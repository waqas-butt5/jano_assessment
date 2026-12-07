import type { TranscriptListProps } from '@/types';

export function TranscriptList({ transcript }: TranscriptListProps) {
  if (transcript.length === 0) {
    return (
      <p className="text-caption text-muted-foreground">
        Questions and answers will appear here as the session progresses.
      </p>
    );
  }

  return (
    <ol className="m-0 flex list-none flex-col gap-3.5 p-0 text-body leading-snug">
      {transcript.map((turn, index) => (
        <li key={`${turn.question}-${index}`} className="flex flex-col gap-2">
          <div className="flex flex-col gap-0.5">
            <span className="text-caption font-semibold text-primary">AI</span>
            <p className="text-body text-foreground">{turn.question}</p>
          </div>
          {turn.answer ? (
            <div className="flex flex-col gap-0.5 border-l-[3px] border-border pl-3.5">
              <span className="text-caption font-semibold text-secondary-ink">Patient</span>
              <p className="text-body text-secondary-ink">{turn.answer}</p>
            </div>
          ) : null}
        </li>
      ))}
    </ol>
  );
}
