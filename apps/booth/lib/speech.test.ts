// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { applySpeechEvent, audioToBase64, createRecognizer, recordAudio } from './speech';

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('applySpeechEvent', () => {
  it('appends final chunks and clears interim', () => {
    let state = { raw: '', interim: '' };
    state = applySpeechEvent(state, { final: false, text: 'Cough' });
    expect(state).toEqual({ raw: '', interim: 'Cough' });
    state = applySpeechEvent(state, { final: true, text: 'for three days' });
    expect(state).toEqual({ raw: 'for three days', interim: '' });
    state = applySpeechEvent(state, { final: false, text: 'and fever' });
    expect(state.interim).toBe('and fever');
    state = applySpeechEvent(state, { final: true, text: 'since yesterday' });
    expect(state).toEqual({ raw: 'for three days since yesterday', interim: '' });
  });
});

describe('createRecognizer', () => {
  it('catches start/stop throws and forwards error codes safely', () => {
    const onError = vi.fn();
    const onEnd = vi.fn();
    class FakeRecognition {
      continuous = false;
      interimResults = false;
      lang = '';
      onresult = null;
      onend: (() => void) | null = null;
      onerror: ((event?: { error?: string }) => void) | null = null;
      start() {
        throw new DOMException('already started', 'InvalidStateError');
      }
      stop() {
        throw new DOMException('not started', 'InvalidStateError');
      }
    }
    vi.stubGlobal('webkitSpeechRecognition', FakeRecognition);

    const recognizer = createRecognizer('en-US', {
      onPartial: vi.fn(),
      onFinal: vi.fn(),
      onEnd,
      onError,
    });
    expect(() => recognizer.start()).not.toThrow();
    expect(onError).toHaveBeenCalledWith('start-failed');
    expect(onEnd).toHaveBeenCalled();
    expect(() => recognizer.stop()).not.toThrow();
  });
});

describe('recordAudio', () => {
  it('returns an empty audio/webm blob when MediaRecorder is unavailable', async () => {
    const stopTrack = vi.fn();
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop: stopTrack }] }) },
    });
    vi.stubGlobal('MediaRecorder', undefined);

    const recorder = await recordAudio();
    const blob = await recorder.stop();
    expect(blob.size).toBe(0);
    expect(stopTrack).toHaveBeenCalled();
  });

  it('resolves immediately without hanging when recorder is already inactive', async () => {
    const stopTrack = vi.fn();
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop: stopTrack }] }) },
    });
    class InactiveRecorder {
      static isTypeSupported() {
        return true;
      }
      state = 'inactive';
      mimeType = 'audio/webm';
      ondataavailable: ((e: { data: Blob }) => void) | null = null;
      onstop: (() => void) | null = null;
      onerror: (() => void) | null = null;
      start() {}
      stop() {
        throw new DOMException('inactive', 'InvalidStateError');
      }
    }
    vi.stubGlobal('MediaRecorder', InactiveRecorder);

    const recorder = await recordAudio();
    const blob = await recorder.stop();
    expect(blob.size).toBe(0);
    expect(stopTrack).toHaveBeenCalled();
  });
});

describe('audioToBase64', () => {
  it('returns null for null/empty blobs and encodes bytes to base64', async () => {
    expect(await audioToBase64(null)).toBeNull();
    expect(await audioToBase64(new Blob([]))).toBeNull();
    expect(await audioToBase64(new Blob(['hello']))).toBe('aGVsbG8=');
  });
});
