// @vitest-environment jsdom
import { act, cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';

const recognizerStop = vi.fn();
let capturedHandlers: { onError?: (code: string) => void; onEnd?: () => void } = {};

vi.mock('@/lib/speech', () => ({
  speechRecognitionAvailable: () => true,
  createRecognizer: (_lang: string, handlers: { onError?: (code: string) => void; onEnd?: () => void }) => {
    capturedHandlers = handlers;
    return {
      start: vi.fn(),
      stop: recognizerStop,
    };
  },
  recordAudio: async () => ({
    stop: async () => new Blob([new Uint8Array(220)], { type: 'audio/webm' }),
  }),
  applySpeechEvent: (state: { raw: string; interim: string }) => state,
}));

import { SpeakBox } from '@/components/booth/SpeakBox';

afterEach(() => {
  cleanup();
  recognizerStop.mockClear();
  capturedHandlers = {};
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

  it('shows elapsed timer and waveform while listening and displays permission errors', async () => {
    render(
      <SpeakBox
        language="en-US"
        value=""
        onChange={vi.fn()}
        disabled={false}
        actions={<button type="button">Send answer</button>}
      />,
    );
    expect(screen.getByRole('button', { name: 'Send answer' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Speak' }));
    expect(screen.getByText(/Listening · 00:00 · tap to stop/i)).toBeInTheDocument();

    act(() => {
      capturedHandlers.onError?.('not-allowed');
      capturedHandlers.onEnd?.();
    });
    expect(await screen.findByRole('alert')).toHaveTextContent(/Microphone permission was blocked/i);
  });

  it('supports embedded variant without outer panel border', () => {
    const { container } = render(
      <SpeakBox language="en-US" value="" onChange={vi.fn()} disabled={false} variant="embedded" />,
    );
    expect(container.firstChild).not.toHaveClass('panel');
  });
});
