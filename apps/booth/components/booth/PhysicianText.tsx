import type { ReactNode } from 'react';
import type { PhysicianSection, PhysicianTextProps } from '@/types';

function renderInlineBold(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={index} className="font-bold text-foreground">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (index === 0) {
      const labelMatch = part.match(/^([A-Za-z][^:\n]{0,60}:)(\s+.+)$/);
      if (labelMatch) {
        return (
          <span key={index}>
            <strong className="font-bold text-foreground">{labelMatch[1]}</strong>
            {labelMatch[2]}
          </span>
        );
      }
    }
    return <span key={index}>{part}</span>;
  });
}

export function PhysicianText({ text }: PhysicianTextProps) {
  const lines = text.split('\n');
  const sections: PhysicianSection[] = [];
  const verifyItems: string[] = [];
  let current: PhysicianSection | null = null;
  let inVerify = false;

  const pushItem = (raw: string) => {
    const cleaned = raw.startsWith('- ') || raw.startsWith('* ') ? raw.slice(2).trim() : raw;
    if (!cleaned) return;
    if (inVerify) {
      verifyItems.push(cleaned);
      return;
    }
    if (!current) {
      current = { heading: null, items: [] };
      sections.push(current);
    }
    current.items.push(cleaned);
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;
    if (line.startsWith('### ')) {
      const heading = line.slice(4).trim();
      if (heading.toLowerCase() === 'information to verify') {
        inVerify = true;
      } else {
        inVerify = false;
        current = { heading, items: [] };
        sections.push(current);
      }
      continue;
    }
    if (line.startsWith('## ')) {
      inVerify = false;
      current = { heading: line.slice(3).trim(), items: [] };
      sections.push(current);
      continue;
    }
    pushItem(line);
  }

  return (
    <article className="flex flex-col gap-5">
      {verifyItems.length > 0 ? (
        <div className="rounded-lg border border-highlight bg-highlight-surface px-4 py-3.5 text-highlight-foreground">
          <h3 className="mb-1.5 text-caption font-bold text-highlight-foreground">Information to verify</h3>
          <ul className="list-disc space-y-1 pl-5 text-body leading-relaxed text-foreground">
            {verifyItems.map((item, idx) => (
              <li key={idx}>{renderInlineBold(item)}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="flex flex-col gap-4">
        {sections.map((section, sectionIndex) =>
          section.heading ? (
            <div
              key={`${section.heading}-${sectionIndex}`}
              className="grid grid-cols-1 gap-x-6 gap-y-1.5 sm:grid-cols-[11rem_minmax(0,1fr)]"
            >
              <h2 className="text-body font-bold leading-relaxed text-foreground">{section.heading}</h2>
              <div className="space-y-1.5 text-body leading-relaxed text-foreground">
                {section.items.map((item, idx) => (
                  <p key={idx}>{renderInlineBold(item)}</p>
                ))}
              </div>
            </div>
          ) : (
            <div key={`intro-${sectionIndex}`} className="space-y-1.5 text-body leading-relaxed text-foreground">
              {section.items.map((item, idx) => (
                <p key={idx}>{renderInlineBold(item)}</p>
              ))}
            </div>
          ),
        )}
      </div>
    </article>
  );
}
