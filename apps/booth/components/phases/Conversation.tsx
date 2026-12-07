'use client';

import { useEffect, useState } from 'react';
import { Volume2, VolumeX } from 'lucide-react';
import { SpeakBox } from '@/components/booth/SpeakBox';
import { WaitingPanel } from '@/components/booth/WaitingPanel';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { SectionPanel } from '@/components/layout/SectionPanel';
import { TranscriptList } from '@/components/layout/TranscriptList';
import { Button } from '@/components/ui/button';
import { SLOW_POLL_THRESHOLD_MS } from '@/constants';
import { audioToBase64 } from '@/lib/speech';
import type { ConversationProps } from '@/types';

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
  const [canReadAloud, setCanReadAloud] = useState(false);
  const [readingAloud, setReadingAloud] = useState(false);
  const waiting = phase === 'waiting' || polling;
  const inputsDisabled = waiting || busy;

  useEffect(() => {
    setCanReadAloud(typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined');
  }, []);

  useEffect(() => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    setReadingAloud(false);
    return () => {
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, [question?.id]);

  useEffect(() => {
    if (!polling) {
      setSlow(false);
      return;
    }
    const timer = window.setTimeout(() => setSlow(true), SLOW_POLL_THRESHOLD_MS);
    return () => window.clearTimeout(timer);
  }, [polling]);

  const toggleReadAloud = () => {
    if (!question || !canReadAloud || typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    if (readingAloud) {
      window.speechSynthesis.cancel();
      setReadingAloud(false);
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(question.text);
      utterance.lang = language;
      utterance.onend = () => setReadingAloud(false);
      utterance.onerror = () => setReadingAloud(false);
      setReadingAloud(true);
      window.speechSynthesis.speak(utterance);
    } catch {
      setReadingAloud(false);
    }
  };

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
      <div className="split min-h-0">
        <div className="flex min-h-0 flex-col gap-4">
          {question ? (
            <div className="panel panel-padding flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-overline uppercase tracking-wide text-primary">
                  AI asks · Question {question.number}
                </p>
                {canReadAloud ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-10 gap-2 rounded-lg px-3.5 text-caption"
                    onClick={toggleReadAloud}
                  >
                    {readingAloud ? (
                      <>
                        <VolumeX className="size-4" aria-hidden="true" />
                        Stop reading
                      </>
                    ) : (
                      <>
                        <Volume2 className="size-4" aria-hidden="true" />
                        Read aloud
                      </>
                    )}
                  </Button>
                ) : null}
              </div>
              <h1 className="text-display leading-snug">{question.text}</h1>
            </div>
          ) : null}
          <SpeakBox
            language={language}
            value={answer}
            onChange={setAnswer}
            disabled={inputsDisabled}
            onRaw={setSttRaw}
            onAudio={setAudio}
            onVoiceUsed={() => setUsedVoice(true)}
            actions={
              <Button
                type="button"
                size="lg"
                className="min-h-12 rounded-[10px] px-6 font-semibold"
                disabled={inputsDisabled || !answer.trim()}
                aria-busy={busy || undefined}
                onClick={() => void send()}
              >
                {busy ? 'Sending…' : 'Send answer'}
              </Button>
            }
          />
        </div>
        <SectionPanel title="Conversation so far" className="min-h-0 gap-4 overflow-hidden">
          <div className="min-h-0 overflow-y-auto pr-1">
            <TranscriptList transcript={transcript} />
          </div>
        </SectionPanel>
      </div>
      {waiting ? <WaitingPanel message={statusMessage} slow={slow} /> : null}
    </div>
  );
}
