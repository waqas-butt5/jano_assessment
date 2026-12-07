// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';

const recognizerStop = vi.fn();

vi.mock('@/lib/speech', () => ({
  speechRecognitionAvailable: () => true,
  createRecognizer: () => ({
    start: vi.fn(),
    stop: recognizerStop,
  }),
  recordAudio: async () => ({
    stop: async () => new Blob([new Uint8Array(220)], { type: 'audio/webm' }),
  }),
  applySpeechEvent: (state: { raw: string; interim: string }, event: { final: boolean; text: string }) => state,
}));

import { SpeakBox } from './SpeakBox';

afterEach(() => {
  cleanup();
  recognizerStop.mockClear();
});

describe('SpeakBox', () => {
  it('stops recognition when the component unmounts while listening', async () => {
    const { unmount } = render(
      <SpeakBox language="en-US" value="" onChange={vi.fn()} disabled={false} />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Speak' }));
    unmount();
    expect(recognizerStop).toHaveBeenCalled();
  });
});