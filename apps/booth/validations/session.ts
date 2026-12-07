import { MIN_VOICE_CLIP_BYTES, VALID_ACCURACY_SCORES, VALIDATION_MESSAGES } from '@/constants';
import type { AiMode } from '@/types';

export function validateAnswerText(text: string): string | null {
  if (!text.trim()) return VALIDATION_MESSAGES.ANSWER_REQUIRED;
  return null;
}

export function validateAccuracyScore(accuracy: number | null): string | null {
  if (!VALID_ACCURACY_SCORES.has(accuracy ?? -1)) {
    return VALIDATION_MESSAGES.ACCURACY_INVALID;
  }
  return null;
}

export function validateVoiceClipSize(byteLength: number): string | null {
  if (byteLength < MIN_VOICE_CLIP_BYTES) {
    return VALIDATION_MESSAGES.VOICE_CLIP_TOO_SHORT;
  }
  return null;
}

export function validateBoothMode(mode: string): mode is AiMode {
  return mode === 'demo' || mode === 'model';
}

export function validateAppPort(port: number): boolean {
  return Number.isInteger(port) && port >= 1 && port <= 65535;
}
