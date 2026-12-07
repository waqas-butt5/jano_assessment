export interface SpeechRecognitionErrorEventLike {
  error?: string;
}

export interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      [index: number]: { transcript: string };
    };
  };
}

export interface SpeechRecognitionLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onend: (() => void) | null;
  onerror: ((event?: SpeechRecognitionErrorEventLike) => void) | null;
  start(): void;
  stop(): void;
}

export type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

export interface SpeechState {
  raw: string;
  interim: string;
}

export interface SpeechEvent {
  final: boolean;
  text: string;
}

export interface RecognizerHandlers {
  onPartial: (text: string) => void;
  onFinal: (text: string) => void;
  onEnd: () => void;
  onError?: (code: string) => void;
}

export interface WaveBar {
  x: number;
  y: number;
  h: number;
  delay: string;
}
