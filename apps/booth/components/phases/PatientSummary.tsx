'use client';

import { useEffect, useState, type ReactNode } from 'react';
import { SpeakBox } from '@/components/booth/SpeakBox';
import { WaitingPanel } from '@/components/booth/WaitingPanel';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { SLOW_POLL_THRESHOLD_MS } from '@/constants';
import { audioToBase64 } from '@/lib/speech';
import type { PatientSummaryProps } from '@/types';

function renderInlineFormatted(text: string): ReactNode[] {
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

function hasStructuredFormatting(text: string): boolean {
  return text.split('\n').some((raw) => {
    const line = raw.trim();
    return (
      line.startsWith('## ') ||
      line.startsWith('### ') ||
      line.startsWith('- ') ||
      line.startsWith('* ') ||
      /\*\*[^*]+\*\*/.test(line) ||
      /^[A-Za-z][^:\n]{0,60}:\s+\S/.test(line)
    );
  });
}

function SummaryContent({ text }: { text: string }) {
  if (!hasStructuredFormatting(text)) {
    return <p className="whitespace-pre-wrap text-lg leading-relaxed text-foreground">{text}</p>;
  }

  const lines = text.split('\n');
  const blocks: ReactNode[] = [];
  let listItems: string[] = [];

  const flushList = (key: string) => {
    if (listItems.length === 0) return;
    blocks.push(
      <ul key={key} className="list-disc space-y-1.5 pl-6 text-lg leading-relaxed text-foreground">
        {listItems.map((item, idx) => (
          <li key={idx}>{renderInlineFormatted(item)}</li>
        ))}
      </ul>,
    );
    listItems = [];
  };

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index].trim();
    if (!line) {
      flushList(`list-${index}`);
      continue;
    }
    if (line.startsWith('- ') || line.startsWith('* ')) {
      listItems.push(line.slice(2).trim());
      continue;
    }
    flushList(`list-${index}`);
    if (line.startsWith('### ')) {
      blocks.push(
        <h3 key={index} className="pt-2 text-lg font-bold text-primary">
          {line.slice(4)}
        </h3>,
      );
    } else if (line.startsWith('## ')) {
      blocks.push(
        <h2 key={index} className="pt-2 text-xl font-bold text-primary first:pt-0">
          {line.slice(3)}
        </h2>,
      );
    } else {
      blocks.push(
        <p key={index} className="text-lg leading-relaxed text-foreground">
          {renderInlineFormatted(line)}
        </p>,
      );
    }
  }
  flushList('list-end');

  return <div className="flex flex-col gap-3">{blocks}</div>;
}

export function PatientSummary({
  version,
  text,
  clarify,
  polling,
  statusMessage,
  busy,
  language,
  aiMode,
  error,
  onSend,
  onRetry,
}: PatientSummaryProps) {
  const [reply, setReply] = useState('');
  const [sttRaw, setSttRaw] = useState<string | null>(null);
  const [audio, setAudio] = useState<Blob | null>(null);
  const [usedVoice, setUsedVoice] = useState(false);
  const [slow, setSlow] = useState(false);
  const inputsDisabled = polling || busy;

  useEffect(() => {
    if (!polling) {
      setSlow(false);
      return;
    }
    const timer = window.setTimeout(() => setSlow(true), SLOW_POLL_THRESHOLD_MS);
    return () => window.clearTimeout(timer);
  }, [polling]);

  const send = async (overrideText?: string) => {
    const trimmed = (overrideText ?? reply).trim();
    if (!trimmed || inputsDisabled) return;
    const mode = usedVoice ? 'voice' : 'typed';
    try {
      await onSend({
        text: trimmed,
        mode,
        sttRaw: mode === 'voice' ? sttRaw : null,
        speechLanguage: mode === 'voice' ? language : null,
        audioBase64: mode === 'voice' ? await audioToBase64(audio) : null,
      });
      setReply('');
      setSttRaw(null);
      setAudio(null);
      setUsedVoice(false);
    } catch {
      // UX-004: keep draft when send fails
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {error ? (
        <ErrorBanner
          id="session-error"
          message={error.message}
          retryable={error.retryable}
          busy={busy}
          onRetry={onRetry}
        />
      ) : null}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Card className="panel panel-padding flex flex-col gap-5 shadow-none">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h1 className="text-title font-bold text-foreground">Here is what you told us</h1>
            <span className="rounded-full bg-secondary px-3 py-1 text-caption font-medium text-primary">
              Version {version}
            </span>
          </div>
          <SummaryContent text={text} />
          {clarify ? (
            <p className="rounded-lg border border-highlight bg-highlight-surface px-4 py-3 text-body-strong text-highlight-foreground">
              {clarify}
            </p>
          ) : null}
          <p className="text-body font-medium text-secondary-ink">
            The patient can say &quot;Yes, that&apos;s correct&quot; or say what to change.
          </p>
          {!polling ? (
            <div className="border-t border-border pt-5">
              <SpeakBox
                variant="embedded"
                language={language}
                value={reply}
                onChange={setReply}
                disabled={inputsDisabled}
                onRaw={setSttRaw}
                onAudio={setAudio}
                onVoiceUsed={() => setUsedVoice(true)}
                actions={
                  <div className="flex flex-wrap items-center gap-2.5">
                    <Button
                      type="button"
                      variant="outline"
                      size="lg"
                      className="min-h-12 rounded-[10px] px-5 font-semibold"
                      disabled={inputsDisabled}
                      onClick={() => void send("Yes, that's correct")}
                    >
                      Confirm summary
                    </Button>
                    <Button
                      type="button"
                      size="lg"
                      className="min-h-12 rounded-[10px] px-6 font-semibold"
                      disabled={inputsDisabled || !reply.trim()}
                      aria-busy={busy || undefined}
                      onClick={() => void send()}
                    >
                      {busy ? 'Sending…' : 'Send to the AI'}
                    </Button>
                  </div>
                }
              />
            </div>
          ) : null}
        </Card>
        <aside className="flex flex-col gap-4">
          <section className="panel panel-padding flex flex-col gap-2">
            <h2 className="text-heading font-bold text-foreground">For the doctor</h2>
            <p className="text-body leading-relaxed text-secondary-ink">
              Readings are left out of the patient&apos;s version by design. They appear in the physician summary.
            </p>
          </section>
          <section className="panel panel-padding flex flex-col gap-2">
            <h2 className="text-heading font-bold text-foreground">How confirmation works</h2>
            <p className="text-body leading-relaxed text-secondary-ink">
              The AI decides if the patient&apos;s reply confirms the summary, asks for changes, or needs clarifying.
            </p>
            {aiMode === 'demo' ? (
              <p className="text-caption leading-relaxed text-muted-foreground">
                In demo mode, only exact &quot;Yes, that&apos;s correct&quot; or &quot;I confirm the summary&quot; confirms; any other wording creates a new version. Use <strong>Confirm summary</strong> when the patient agrees.
              </p>
            ) : null}
          </section>
        </aside>
      </div>
      {polling ? <WaitingPanel message={statusMessage} slow={slow} /> : null}
    </div>
  );
}
