import type {
  RecognizerHandlers,
  SpeechEvent,
  SpeechRecognitionCtor,
  SpeechState,
} from '@/types/speech';

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | undefined {
  if (typeof window === 'undefined') return undefined;
  const win = window as Window & {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition;
}

export function applySpeechEvent(state: SpeechState, event: SpeechEvent) {
  if (event.final) return { raw: `${state.raw} ${event.text}`.trim(), interim: '' };
  return { raw: state.raw, interim: event.text };
}

export function speechRecognitionAvailable() {
  return Boolean(getSpeechRecognitionCtor());
}

export function createRecognizer(lang: string, handlers: RecognizerHandlers) {
  const Ctor = getSpeechRecognitionCtor();
  if (!Ctor) throw new Error('Speech recognition is unavailable.');
  const recognition = new Ctor();
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.lang = lang;
  recognition.onresult = (event) => {
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const result = event.results[i];
      const text = result[0]?.transcript ?? '';
      if (!text.trim()) continue;
      if (result.isFinal) handlers.onFinal(text);
      else handlers.onPartial(text);
    }
  };
  recognition.onend = handlers.onEnd;
  recognition.onerror = (event) => {
    handlers.onError?.(event?.error ?? 'unknown');
    handlers.onEnd();
  };
  return {
    start() {
      try {
        recognition.start();
      } catch {
        handlers.onError?.('start-failed');
        handlers.onEnd();
      }
    },
    stop() {
      try {
        recognition.stop();
      } catch {
        // Already stopped or not started
      }
    },
  };
}

export async function recordAudio(): Promise<{ stop(): Promise<Blob> }> {
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    return { stop: async () => new Blob([], { type: 'audio/webm' }) };
  }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const stopTracks = () => {
    stream.getTracks().forEach((track) => {
      try {
        track.stop();
      } catch {
        // Ignore already-stopped track
      }
    });
  };
  if (typeof MediaRecorder === 'undefined') {
    stopTracks();
    return { stop: async () => new Blob([], { type: 'audio/webm' }) };
  }
  const mimeType =
    typeof MediaRecorder.isTypeSupported === 'function' && MediaRecorder.isTypeSupported('audio/webm')
      ? 'audio/webm'
      : '';
  let recorder: MediaRecorder;
  try {
    recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
  } catch {
    stopTracks();
    return { stop: async () => new Blob([], { type: 'audio/webm' }) };
  }
  const chunks: BlobPart[] = [];
  recorder.ondataavailable = (event) => {
    if (event.data && event.data.size > 0) chunks.push(event.data);
  };
  try {
    recorder.start();
  } catch {
    stopTracks();
    return { stop: async () => new Blob([], { type: 'audio/webm' }) };
  }
  return {
    stop: () =>
      new Promise((resolve) => {
        let settled = false;
        const finish = (blob: Blob) => {
          if (settled) return;
          settled = true;
          stopTracks();
          resolve(blob);
        };
        if (recorder.state === 'inactive') {
          finish(new Blob(chunks, { type: mimeType || recorder.mimeType || 'audio/webm' }));
          return;
        }
        recorder.onstop = () => {
          finish(new Blob(chunks, { type: mimeType || recorder.mimeType || 'audio/webm' }));
        };
        recorder.onerror = () => {
          finish(new Blob([], { type: 'audio/webm' }));
        };
        try {
          recorder.stop();
        } catch {
          finish(new Blob(chunks, { type: mimeType || recorder.mimeType || 'audio/webm' }));
        }
      }),
  };
}

export async function audioToBase64(blob: Blob | null): Promise<string | null> {
  if (!blob || blob.size === 0) return null;
  try {
    let buffer: ArrayBuffer;
    if (typeof blob.arrayBuffer === 'function') {
      buffer = await blob.arrayBuffer();
    } else {
      buffer = await new Promise<ArrayBuffer>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result as ArrayBuffer);
        reader.onerror = () => reject(reader.error ?? new Error('Failed to read audio blob'));
        reader.readAsArrayBuffer(blob);
      });
    }
    const bytes = new Uint8Array(buffer);
    const chunkSize = 8192;
    let binary = '';
    for (let offset = 0; offset < bytes.length; offset += chunkSize) {
      const slice = bytes.subarray(offset, offset + chunkSize);
      binary += String.fromCharCode(...slice);
    }
    return btoa(binary);
  } catch {
    return null;
  }
}
