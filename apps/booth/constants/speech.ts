import type { WaveBar } from '@/types/speech';

export const WAVE_BARS: WaveBar[] = [
  { x: 0, y: 16, h: 8, delay: '0s' },
  { x: 10, y: 10, h: 20, delay: '0.1s' },
  { x: 20, y: 4, h: 32, delay: '0.2s' },
  { x: 30, y: 12, h: 16, delay: '0.3s' },
  { x: 40, y: 6, h: 28, delay: '0.15s' },
  { x: 50, y: 14, h: 12, delay: '0.25s' },
  { x: 60, y: 8, h: 24, delay: '0.05s' },
  { x: 70, y: 2, h: 36, delay: '0.35s' },
  { x: 80, y: 12, h: 16, delay: '0.2s' },
  { x: 90, y: 16, h: 8, delay: '0.1s' },
  { x: 100, y: 10, h: 20, delay: '0.3s' },
  { x: 110, y: 6, h: 28, delay: '0.15s' },
  { x: 120, y: 14, h: 12, delay: '0.25s' },
];

export const IDLE_DOTS = [130, 140, 150, 160, 170, 180, 190] as const;

export const SPEECH_ERROR_MESSAGES = {
  PERMISSION_BLOCKED:
    'Microphone permission was blocked. Allow microphone access in Chrome, or type the answer below.',
  AUDIO_CAPTURE:
    'No microphone was found. Check the microphone connection, or type the answer below.',
  NETWORK:
    'Speech recognition could not reach the network. You can try again or type the answer below.',
  NO_SPEECH:
    'No speech was detected. Press Speak to try again, or type the answer below.',
  UNEXPECTED:
    'Voice capture stopped unexpectedly. You can press Speak again or type the answer below.',
  START_FAILED:
    'Voice capture could not start. You can type the answer below.',
} as const;
