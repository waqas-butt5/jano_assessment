'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Textarea } from '@/components/ui/textarea';
import { applySpeechEvent, createRecognizer, recordAudio, speechRecognitionAvailable } from '@/lib/speech';

type SpeakBoxProps = {
  language: string;
  value: string;
  onChange: (value: string) => void;
  disabled: boolean;
  onAudio?: (blob: Blob | null) => void;
  onRaw?: (text: string | null) => void;
  onVoiceUsed?: () => void;
};

export function SpeakBox({ language, value, onChange, disabled, onAudio, onRaw, onVoiceUsed }: SpeakBoxProps) {
  const [listening, setListening] = useState(false);
  const [editedLocal, setEditedLocal] = useState(false);
  const editedLocalRef = useRef(false);
  const [speechState, setSpeechState] = useState({ raw: '', interim: '' });
  const recognizerRef = useRef<ReturnType<typeof createRecognizer> | null>(null);
  const recorderRef = useRef<{ stop(): Promise<Blob> } | null>(null);
  const canSpeak = speechRecognitionAvailable();

  const resetSpeech = useCallback(() => {
    setSpeechState({ raw: '', interim: '' });
    onRaw?.(null);
    onAudio?.(null);
  }, [onAudio, onRaw]);

  const stopListening = useCallback(async () => {
    recognizerRef.current?.stop();
    recognizerRef.current = null;
    const recorder = recorderRef.current;
    recorderRef.current = null;
    if (recorder) {
      const blob = await recorder.stop();
      onAudio?.(blob.size > 0 ? blob : null);
    }
    setListening(false);
    setSpeechState((prev) => {
      if (!editedLocalRef.current && prev.raw.trim()) onChange(prev.raw.trim());
      onRaw?.(prev.raw.trim() || null);
      return { ...prev, interim: '' };
    });
  }, [onAudio, onChange, onRaw]);

  const startListening = useCallback(async () => {
    if (!canSpeak || disabled) return;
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
    const recognizer = createRecognizer(language, {
      onPartial: (text) => {
        setSpeechState((prev) => {
          const next = applySpeechEvent(prev, { final: false, text });
          onRaw?.(next.raw.trim() || null);
          if (!editedLocalRef.current) onChange(next.raw.trim() ? `${next.raw} ${next.interim}`.trim() : next.interim);
          return next;
        });
      },
      onFinal: (text) => {
        setSpeechState((prev) => {
          const next = applySpeechEvent(prev, { final: true, text });
          onRaw?.(next.raw.trim() || null);
          if (!editedLocalRef.current) onChange(next.raw.trim());
          return next;
        });
      },
      onEnd: () => {
        void stopListening();
      },
    });
    recognizerRef.current = recognizer;
    recognizer.start();
  }, [canSpeak, disabled, language, onChange, onRaw, onVoiceUsed, resetSpeech, stopListening]);

  useEffect(() => {
    if (disabled && listening) void stopListening();
  }, [disabled, listening, stopListening]);

  useEffect(() => {
    return () => {
      if (listening) void stopListening();
    };
  }, [listening, stopListening]);

  const displayValue =
    listening && !editedLocal
      ? `${speechState.raw} ${speechState.interim}`.trim() || value
      : value;

  return (
    <Card className="flex flex-col gap-4 p-6">
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant={listening ? 'default' : 'outline'}
          className="min-h-11"
          disabled={disabled || !canSpeak}
          aria-pressed={listening}
          onClick={() => void (listening ? stopListening() : startListening())}
        >
          {listening ? 'Stop listening' : 'Speak'}
        </Button>
        {!canSpeak ? (
          <p className="text-sm text-muted-foreground">
            Speech recognition needs Google Chrome. You can still type the answer.
          </p>
        ) : null}
      </div>
      <label className="flex flex-col gap-2 text-sm font-medium">
        What the AI will receive (edit if misheard)
        <Textarea
          className="min-h-28 text-base"
          value={displayValue}
          disabled={disabled}
          onChange={(event) => {
            editedLocalRef.current = true;
            setEditedLocal(true);
            onChange(event.target.value);
          }}
        />
      </label>
    </Card>
  );
}