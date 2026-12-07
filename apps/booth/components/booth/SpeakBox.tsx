'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { IDLE_DOTS, SPEECH_ERROR_MESSAGES, WAVE_BARS } from '@/constants';
import { applySpeechEvent, createRecognizer, recordAudio, speechRecognitionAvailable } from '@/lib/speech';
import { cn } from '@/lib/utils';
import type { SpeakBoxProps } from '@/types';

function formatElapsed(seconds: number) {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

function speechErrorMessage(code: string): string | null {
  if (code === 'aborted') return null;
  if (code === 'not-allowed' || code === 'service-not-allowed') {
    return SPEECH_ERROR_MESSAGES.PERMISSION_BLOCKED;
  }
  if (code === 'audio-capture') {
    return SPEECH_ERROR_MESSAGES.AUDIO_CAPTURE;
  }
  if (code === 'network') {
    return SPEECH_ERROR_MESSAGES.NETWORK;
  }
  if (code === 'no-speech') {
    return SPEECH_ERROR_MESSAGES.NO_SPEECH;
  }
  return SPEECH_ERROR_MESSAGES.UNEXPECTED;
}

function MicIcon({ className }: { className?: string }) {
  return (
    <svg className={className} width="26" height="26" viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">
      <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3zm5-3a1 1 0 1 0-2 0 5 5 0 0 1-10 0 1 1 0 1 0-2 0 7 7 0 0 0 6 6.92V21H9a1 1 0 1 0 0 2h6a1 1 0 1 0 0-2h-2v-3.08A7 7 0 0 0 17 11z" />
    </svg>
  );
}

function StopIcon({ className }: { className?: string }) {
  return (
    <svg className={className} width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" />
    </svg>
  );
}

function Waveform({ active }: { active: boolean }) {
  if (!active) return null;
  return (
    <svg
      width="200"
      height="40"
      viewBox="0 0 200 40"
      aria-hidden="true"
      className="ml-auto hidden shrink-0 sm:block"
    >
      <g className="fill-primary">
        {WAVE_BARS.map((bar) => (
          <rect
            key={bar.x}
            x={bar.x}
            y={bar.y}
            width="5"
            height={bar.h}
            rx="2"
            className="booth-wave-bar"
            style={{ animationDelay: bar.delay }}
          />
        ))}
      </g>
      <g className="fill-input">
        {IDLE_DOTS.map((x) => (
          <rect key={x} x={x} y="17" width="5" height="6" rx="2" />
        ))}
      </g>
    </svg>
  );
}

export function SpeakBox({
  language,
  value,
  onChange,
  disabled,
  onAudio,
  onRaw,
  onVoiceUsed,
  variant = 'panel',
  actions,
}: SpeakBoxProps) {
  const [canSpeak, setCanSpeak] = useState(false);
  const [listening, setListening] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [speechError, setSpeechError] = useState<string | null>(null);
  const [editedLocal, setEditedLocal] = useState(false);
  const editedLocalRef = useRef(false);
  const [speechState, setSpeechState] = useState({ raw: '', interim: '' });
  const recognizerRef = useRef<ReturnType<typeof createRecognizer> | null>(null);
  const recorderRef = useRef<{ stop(): Promise<Blob> } | null>(null);
  const stoppingRef = useRef(false);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    setCanSpeak(speechRecognitionAvailable());
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!listening) {
      setElapsedSeconds(0);
      return;
    }
    const timer = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [listening]);

  const resetSpeech = useCallback(() => {
    setSpeechState({ raw: '', interim: '' });
    setSpeechError(null);
    onRaw?.(null);
    onAudio?.(null);
  }, [onAudio, onRaw]);

  const stopListening = useCallback(async () => {
    if (stoppingRef.current) return;
    stoppingRef.current = true;
    try {
      const recognizer = recognizerRef.current;
      recognizerRef.current = null;
      recognizer?.stop();

      const recorder = recorderRef.current;
      recorderRef.current = null;
      if (recorder) {
        try {
          const blob = await recorder.stop();
          if (mountedRef.current) {
            onAudio?.(blob.size > 0 ? blob : null);
          }
        } catch {
          if (mountedRef.current) onAudio?.(null);
        }
      }
      if (!mountedRef.current) return;
      setListening(false);
      setSpeechState((prev) => {
        if (!editedLocalRef.current && prev.raw.trim()) onChange(prev.raw.trim());
        onRaw?.(prev.raw.trim() || null);
        return { ...prev, interim: '' };
      });
    } finally {
      stoppingRef.current = false;
    }
  }, [onAudio, onChange, onRaw]);

  const startListening = useCallback(async () => {
    if (!canSpeak || disabled || listening) return;
    onVoiceUsed?.();
    resetSpeech();
    editedLocalRef.current = false;
    setEditedLocal(false);
    setListening(true);
    try {
      recorderRef.current = await recordAudio();
    } catch {
      recorderRef.current = null;
    }
    try {
      const recognizer = createRecognizer(language, {
        onPartial: (text) => {
          if (!mountedRef.current) return;
          setSpeechState((prev) => {
            const next = applySpeechEvent(prev, { final: false, text });
            onRaw?.(next.raw.trim() || null);
            if (!editedLocalRef.current) {
              onChange(next.raw.trim() ? `${next.raw} ${next.interim}`.trim() : next.interim);
            }
            return next;
          });
        },
        onFinal: (text) => {
          if (!mountedRef.current) return;
          setSpeechState((prev) => {
            const next = applySpeechEvent(prev, { final: true, text });
            onRaw?.(next.raw.trim() || null);
            if (!editedLocalRef.current) onChange(next.raw.trim());
            return next;
          });
        },
        onError: (code) => {
          if (!mountedRef.current) return;
          const message = speechErrorMessage(code);
          if (message) setSpeechError(message);
        },
        onEnd: () => {
          void stopListening();
        },
      });
      recognizerRef.current = recognizer;
      recognizer.start();
    } catch {
      if (mountedRef.current) {
        setSpeechError(SPEECH_ERROR_MESSAGES.START_FAILED);
      }
      await stopListening();
    }
  }, [canSpeak, disabled, language, listening, onChange, onRaw, onVoiceUsed, resetSpeech, stopListening]);

  useEffect(() => {
    if (disabled && listening) void stopListening();
  }, [disabled, listening, stopListening]);

  useEffect(() => {
    return () => {
      recognizerRef.current?.stop();
      recognizerRef.current = null;
      const recorder = recorderRef.current;
      recorderRef.current = null;
      if (recorder) void recorder.stop().catch(() => {});
    };
  }, []);

  const displayValue =
    listening && !editedLocal
      ? `${speechState.raw} ${speechState.interim}`.trim() || value
      : value;

  const speakLabel = listening ? 'Stop listening' : 'Speak';

  return (
    <section
      className={cn(
        'flex min-h-0 flex-1 flex-col gap-4',
        variant === 'panel' && 'panel panel-padding',
      )}
    >
      <div className="flex flex-wrap items-center gap-4">
        <Button
          type="button"
          variant={listening ? 'default' : 'outline'}
          size="icon"
          className={cn(
            'h-[4.5rem] w-[4.5rem] shrink-0 rounded-full shadow-none transition-colors focus-visible:ring-2 focus-visible:ring-offset-2',
            listening
              ? 'border-0 bg-accent text-accent-foreground hover:bg-accent/90'
              : 'border border-input bg-secondary text-primary hover:bg-secondary/80',
          )}
          disabled={disabled || !canSpeak}
          aria-pressed={listening}
          aria-label={speakLabel}
          onClick={() => void (listening ? stopListening() : startListening())}
        >
          {listening ? <StopIcon className="text-accent-foreground" /> : <MicIcon />}
        </Button>
        <div className="flex min-w-0 flex-col gap-1">
          <span className="text-body-strong text-foreground">
            {listening ? `Listening · ${formatElapsed(elapsedSeconds)} · tap to stop` : 'Press to talk'}
          </span>
          <span className="text-caption text-muted-foreground">
            {listening
              ? 'Patient is answering. Press to stop.'
              : 'Patient answers aloud; you can fix the text before sending.'}
          </span>
        </div>
        <Waveform active={listening} />
        {!canSpeak ? (
          <p className="w-full text-caption text-muted-foreground">
            Speech recognition needs Google Chrome. You can still type the answer.
          </p>
        ) : null}
      </div>
      {speechError ? (
        <p role="alert" className="rounded-lg border border-destructive/30 bg-danger-tint px-3.5 py-2.5 text-caption font-medium text-danger-surface">
          {speechError}
        </p>
      ) : null}
      <label className="flex min-h-0 flex-1 flex-col gap-2 text-caption font-semibold text-secondary-ink">
        What the AI will receive (edit if misheard)
        <Textarea
          className="min-h-24 flex-1 text-lg leading-relaxed text-foreground"
          value={displayValue}
          disabled={disabled}
          onChange={(event) => {
            editedLocalRef.current = true;
            setEditedLocal(true);
            onChange(event.target.value);
          }}
        />
      </label>
      {actions ? <div className="flex flex-wrap items-center justify-end gap-2.5 pt-1">{actions}</div> : null}
    </section>
  );
}
