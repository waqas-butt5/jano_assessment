'use client';

import { useEffect, useState } from 'react';
import { SpeakBox } from '@/components/SpeakBox';
import { WaitingPanel } from '@/components/WaitingPanel';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import type { AnswerInput } from '@/lib/client/api';

type PatientSummaryProps = {
  version: number;
  text: string;
  clarify: string | null;
  polling: boolean;
  statusMessage: string | null;
  busy: boolean;
  language: string;
  onSend: (input: AnswerInput) => void | Promise<void>;
};

async function audioToBase64(blob: Blob | null) {
  if (!blob || blob.size === 0) return null;
  const buffer = await blob.arrayBuffer();
  const bytes = new Uint8Array(buffer);
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

export function PatientSummary({
  version,
  text,
  clarify,
  polling,
  statusMessage,
  busy,
  language,
  onSend,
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
    const timer = window.setTimeout(() => setSlow(true), 5000);
    return () => window.clearTimeout(timer);
  }, [polling]);

  const send = async () => {
    const trimmed = reply.trim();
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
    <div className="flex flex-col gap-4">
      <Card className="space-y-4 p-6">
        <p className="text-sm font-medium text-muted-foreground">Version {version}</p>
        <p className="whitespace-pre-wrap text-lg leading-relaxed">{text}</p>
        {clarify ? <p className="text-sm font-medium text-primary">{clarify}</p> : null}
        <p className="text-sm text-muted-foreground">
          The patient can say &quot;Yes, that&apos;s correct&quot; or say what to change.
        </p>
        {!polling ? (
          <>
            <SpeakBox
              language={language}
              value={reply}
              onChange={setReply}
              disabled={inputsDisabled}
              onRaw={setSttRaw}
              onAudio={setAudio}
              onVoiceUsed={() => setUsedVoice(true)}
            />
            <div className="flex justify-end">
              <Button
                type="button"
                className="min-h-11"
                disabled={inputsDisabled || !reply.trim()}
                aria-busy={busy || undefined}
                onClick={() => void send()}
              >
                {busy ? 'Sending…' : 'Send to the AI'}
              </Button>
            </div>
          </>
        ) : null}
      </Card>
      {polling ? <WaitingPanel message={statusMessage} slow={slow} /> : null}
    </div>
  );
}