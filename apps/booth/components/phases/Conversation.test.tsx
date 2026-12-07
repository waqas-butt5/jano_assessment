// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { StopDialog } from '@/components/booth/StopDialog';
import { Conversation } from './Conversation';

afterEach(() => {
  cleanup();
});

const QUESTION = {
  id: 'q1',
  text: 'Please describe the health concern you would like to discuss today. (API demo)',
  number: 1,
};

const baseProps = {
  question: QUESTION,
  transcript: [{ question: 'Earlier question', answer: 'Earlier answer' }],
  phase: 'conversation' as const,
  polling: false,
  statusMessage: null,
  error: null,
  busy: false,
  language: 'en-US',
  onSend: vi.fn(),
  onRetry: vi.fn(),
};

describe('Conversation', () => {
  it('renders the AI question as a heading', () => {
    render(<Conversation {...baseProps} />);
    expect(screen.getByRole('heading', { level: 1, name: QUESTION.text })).toBeInTheDocument();
  });

  it('styles the AI question as display typography', () => {
    render(<Conversation {...baseProps} />);
    expect(screen.getByRole('heading', { level: 1, name: QUESTION.text })).toHaveClass('text-display');
  });

  it('disables Send until the doctor types an answer', async () => {
    const onSend = vi.fn();
    render(<Conversation {...baseProps} onSend={onSend} />);
    const send = screen.getByRole('button', { name: 'Send answer' });
    expect(send).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/What the AI will receive/i), 'Cough for three days');
    expect(send).toBeEnabled();
    await userEvent.click(send);
    expect(onSend).toHaveBeenCalledWith({
      text: 'Cough for three days',
      mode: 'typed',
      sttRaw: null,
      speechLanguage: null,
      audioBase64: null,
    });
  });

  it('keeps the question visible while polling and disables Send', () => {
    render(
      <Conversation
        {...baseProps}
        polling
        phase="waiting"
        statusMessage="The consultation summary is being prepared."
      />,
    );
    expect(screen.getByRole('heading', { level: 1, name: QUESTION.text })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Send answer' })).toBeDisabled();
    expect(screen.getByRole('status')).toHaveTextContent('The consultation summary is being prepared.');
  });

  it('keeps the textarea value when onSend rejects', async () => {
    const onSend = vi.fn().mockRejectedValue(new Error('network'));
    render(<Conversation {...baseProps} onSend={onSend} />);
    const field = screen.getByLabelText(/What the AI will receive/i);
    await userEvent.type(field, 'Cough for three days');
    await userEvent.click(screen.getByRole('button', { name: 'Send answer' }));
    await waitFor(() => expect(onSend).toHaveBeenCalled());
    expect(field).toHaveValue('Cough for three days');
  });

  it('shows Retry for retryable errors without removing the transcript', async () => {
    const onRetry = vi.fn();
    render(
      <Conversation
        {...baseProps}
        error={{ message: 'The booth did not answer in time. Try again.', retryable: true }}
        onRetry={onRetry}
      />,
    );
    expect(screen.getByText(/Earlier question/i)).toBeInTheDocument();
    const retry = screen.getByRole('button', { name: 'Retry' });
    await userEvent.click(retry);
    expect(onRetry).toHaveBeenCalled();
  });
});

describe('StopDialog', () => {
  it('disables the trigger when disabled is true', () => {
    render(<StopDialog onStop={vi.fn()} disabled />);
    expect(screen.getByRole('button', { name: 'Stop session' })).toBeDisabled();
  });

  it('calls onStop when Patient left is chosen', async () => {
    const onStop = vi.fn();
    render(<StopDialog onStop={onStop} />);
    await userEvent.click(screen.getByRole('button', { name: 'Stop session' }));
    await userEvent.click(screen.getByRole('radio', { name: 'Patient left' }));
    await userEvent.click(screen.getByRole('button', { name: 'End session' }));
    expect(onStop).toHaveBeenCalledWith('patient_exit');
  });

  it('returns focus to Stop session after cancel', async () => {
    render(<StopDialog onStop={vi.fn()} />);
    const stopButton = screen.getByRole('button', { name: 'Stop session' });
    await userEvent.click(stopButton);
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(stopButton).toHaveFocus());
  });
});