'use client';

import { useEffect, useState } from 'react';
import { SpeakBox } from '@/components/SpeakBox';
import { WaitingPanel } from '@/components/WaitingPanel';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import type { AnswerInput } from '@/lib/client/api';

type ConversationProps = {
  question: { id: string; text: string; number: number } | null;
  transcript: { question: string; answer: string | null }[];
  phase: 'conversation' | 'waiting';
  polling: boolean;
  statusMessage: string | null;
  error: { message: string; retryable: boolean } | null;
  busy: boolean;
  language: string;
  onSend: (input: AnswerInput) => void | Promise<void>;
  onRetry: () => void;
};

async function audioToBase64(blob: Blob | null) {
  if (!blob || blob.size === 0) return null;
  const buffer = await blob.arrayBuffer();
  const bytes = new Uint8Array(buffer);
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

export function Conversation({
  question,
  transcript,
  phase,
  polling,
  statusMessage,
  error,
  busy,
  language,
  onSend,
  onRetry,
}: ConversationProps) {
  const [answer, setAnswer] = useState('');
  const [sttRaw, setSttRaw] = useState<string | null>(null);
  const [audio, setAudio] = useState<Blob | null>(null);
  const [usedVoice, setUsedVoice] = useState(false);
  const [slow, setSlow] = useState(false);
  const waiting = phase === 'waiting' || polling;
  const inputsDisabled = waiting || busy;

  useEffect(() => {
    if (!polling) {
      setSlow(false);
      return;
    }
    const timer = window.setTimeout(() => setSlow(true), 5000);
    return () => window.clearTimeout(timer);
  }, [polling]);

  const send = async () => {
    const text = answer.trim();
    if (!text || inputsDisabled) return;
    const mode = usedVoice ? 'voice' : 'typed';
    try {
      await onSend({
        text,
        mode,
        sttRaw: mode === 'voice' ? sttRaw : null,
        speechLanguage: mode === 'voice' ? language : null,
        audioBase64: mode === 'voice' ? await audioToBase64(audio) : null,
      });
      setAnswer('');
      setSttRaw(null);
      setAudio(null);
      setUsedVoice(false);
    } catch {
      // UX-004: keep draft when send fails
    }
  };

  return (
    <div className="flex flex-col gap-4">
      {error ? (
        <div id="session-error" role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm">
          <p>{error.message}</p>
          {error.retryable ? (
            <Button type="button" variant="outline" className="mt-3 min-h-11" disabled={busy} onClick={() => void onRetry()}>
              Retry
            </Button>
          ) : null}
        </div>
      ) : null}
      <div className="split">
        <div className="flex flex-col gap-4">
          {question ? (
            <Card className="p-6">
              <h1 className="text-2xl font-semibold leading-snug">{question.text}</h1>
            </Card>
          ) : null}
          <SpeakBox
            language={language}
            value={answer}
            onChange={setAnswer}
            disabled={inputsDisabled}
            onRaw={setSttRaw}
            onAudio={setAudio}
            onVoiceUsed={() => setUsedVoice(true)}
          />
          <div className="flex justify-end">
            <Button
              type="button"
              className="min-h-11"
              disabled={inputsDisabled || !answer.trim()}
              aria-busy={busy || undefined}
              onClick={() => void send()}
            >
              {busy ? 'Sending…' : 'Send answer'}
            </Button>
          </div>
        </div>
        <Card className="p-6">
          <h2 className="mb-4 text-base font-semibold">Conversation so far</h2>
          <ol className="flex list-decimal flex-col gap-4 pl-5 text-sm leading-relaxed">
            {transcript.map((turn, index) => (
              <li key={`${turn.question}-${index}`}>
                <p className="font-medium text-primary">{turn.question}</p>
                {turn.answer ? <p className="text-muted-foreground">{turn.answer}</p> : null}
              </li>
            ))}
          </ol>
        </Card>
      </div>
      {waiting ? <WaitingPanel message={statusMessage} slow={slow} /> : null}
    </div>
  );
}