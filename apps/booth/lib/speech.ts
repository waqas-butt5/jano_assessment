type SpeechRecognitionLike = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
  start(): void;
  stop(): void;
};

type SpeechRecognitionEventLike = {
  resultIndex: number;
  results: { length: number; [index: number]: { isFinal: boolean; [index: number]: { transcript: string } } };
};

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

export function applySpeechEvent(state: { raw: string; interim: string }, event: { final: boolean; text: string }) {
  if (event.final) return { raw: `${state.raw} ${event.text}`.trim(), interim: '' };
  return { raw: state.raw, interim: event.text };
}

export function speechRecognitionAvailable() {
  if (typeof window === 'undefined') return false;
  return Boolean((window as Window & { webkitSpeechRecognition?: SpeechRecognitionCtor }).webkitSpeechRecognition);
}

export function createRecognizer(
  lang: string,
  handlers: { onPartial: (text: string) => void; onFinal: (text: string) => void; onEnd: () => void },
) {
  const Ctor = (window as Window & { webkitSpeechRecognition?: SpeechRecognitionCtor }).webkitSpeechRecognition;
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
  recognition.onerror = handlers.onEnd;
  return {
    start() {
      recognition.start();
    },
    stop() {
      recognition.stop();
    },
  };
}

export async function recordAudio(): Promise<{ stop(): Promise<Blob> }> {
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    return { stop: async () => new Blob([], { type: 'audio/webm' }) };
  }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const mimeType = typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : '';
  const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
  const chunks: BlobPart[] = [];
  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) chunks.push(event.data);
  };
  recorder.start();
  return {
    stop: () =>
      new Promise((resolve) => {
        recorder.onstop = () => {
          stream.getTracks().forEach((track) => track.stop());
          resolve(new Blob(chunks, { type: mimeType || recorder.mimeType || 'audio/webm' }));
        };
        recorder.stop();
      }),
  };
}