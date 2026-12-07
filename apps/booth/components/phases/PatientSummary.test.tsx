// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PatientSummary } from './PatientSummary';

afterEach(() => {
  cleanup();
});

const SUMMARY_TEXT = 'Cough for three days.\n\nPlease check whether this summary is accurate.';

describe('PatientSummary', () => {
  it('preserves line breaks in the summary text', () => {
    render(
      <PatientSummary
        version={1}
        text={SUMMARY_TEXT}
        clarify={null}
        polling={false}
        statusMessage={null}
        busy={false}
        language="en-US"
        onSend={vi.fn()}
      />,
    );
    const summary = screen.getByText((_, element) => element?.tagName === 'P' && element.textContent === SUMMARY_TEXT);
    expect(summary).toHaveClass('whitespace-pre-wrap');
  });

  it('sends the patient reply through onSend', async () => {
    const onSend = vi.fn();
    render(
      <PatientSummary
        version={1}
        text={SUMMARY_TEXT}
        clarify={null}
        polling={false}
        statusMessage={null}
        busy={false}
        language="en-US"
        onSend={onSend}
      />,
    );
    await userEvent.type(screen.getByLabelText(/What the AI will receive/i), "Yes, that's correct");
    await userEvent.click(screen.getByRole('button', { name: 'Send to the AI' }));
    expect(onSend).toHaveBeenCalledWith({
      text: "Yes, that's correct",
      mode: 'typed',
      sttRaw: null,
      speechLanguage: null,
      audioBase64: null,
    });
  });

  it('shows clarify above the input and keeps the summary visible', () => {
    render(
      <PatientSummary
        version={1}
        text={SUMMARY_TEXT}
        clarify="Please say whether the summary is right."
        polling={false}
        statusMessage={null}
        busy={false}
        language="en-US"
        onSend={vi.fn()}
      />,
    );
    expect(screen.getByText('Please say whether the summary is right.')).toBeInTheDocument();
    expect(screen.getByText((_, element) => element?.tagName === 'P' && element.textContent === SUMMARY_TEXT)).toBeInTheDocument();
  });

  it('keeps the reply when onSend rejects', async () => {
    const onSend = vi.fn().mockRejectedValue(new Error('network'));
    render(
      <PatientSummary
        version={1}
        text={SUMMARY_TEXT}
        clarify={null}
        polling={false}
        statusMessage={null}
        busy={false}
        language="en-US"
        onSend={onSend}
      />,
    );
    const field = screen.getByLabelText(/What the AI will receive/i);
    await userEvent.type(field, "Yes, that's correct");
    await userEvent.click(screen.getByRole('button', { name: 'Send to the AI' }));
    await waitFor(() => expect(onSend).toHaveBeenCalled());
    expect(field).toHaveValue("Yes, that's correct");
  });

  it('hides send while polling and shows waiting copy', () => {
    render(
      <PatientSummary
        version={1}
        text={SUMMARY_TEXT}
        clarify={null}
        polling
        statusMessage="The consultation summary is being prepared."
        busy={false}
        language="en-US"
        onSend={vi.fn()}
      />,
    );
    expect(screen.queryByRole('button', { name: 'Send to the AI' })).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('The consultation summary is being prepared.');
  });

  it('renders Jano heading, doctor note sidebar, and Retry banner when error is retryable', async () => {
    const onRetry = vi.fn();
    render(
      <PatientSummary
        version={2}
        text={SUMMARY_TEXT}
        clarify={null}
        polling={false}
        statusMessage={null}
        busy={false}
        language="en-US"
        error={{ message: 'Could not reach AI', retryable: true }}
        onSend={vi.fn()}
        onRetry={onRetry}
      />,
    );
    expect(screen.getByRole('heading', { name: /Here is what you told us/i })).toBeInTheDocument();
    expect(screen.getByText(/For the doctor/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('sends the exact confirmation phrase via Confirm summary and shows demo mode hint', async () => {
    const onSend = vi.fn();
    render(
      <PatientSummary
        version={2}
        text={SUMMARY_TEXT}
        clarify={null}
        polling={false}
        statusMessage={null}
        busy={false}
        language="en-US"
        aiMode="demo"
        onSend={onSend}
      />,
    );
    expect(screen.getByText(/In demo mode, only exact/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Confirm summary' }));
    expect(onSend).toHaveBeenCalledWith({
      text: "Yes, that's correct",
      mode: 'typed',
      sttRaw: null,
      speechLanguage: null,
      audioBase64: null,
    });
  });

  it('bolds section titles and Title: value labels in the patient summary', () => {
    render(
      <PatientSummary
        version={2}
        text={'## Your main concern\n\nPatient correction (pending manual review): Started yesterday.'}
        clarify={null}
        polling={false}
        statusMessage={null}
        busy={false}
        language="en-US"
        onSend={vi.fn()}
      />,
    );
    expect(screen.getByRole('heading', { name: 'Here is what you told us' })).toHaveClass('font-bold');
    expect(screen.getByRole('heading', { name: 'Your main concern' })).toHaveClass('font-bold');
    expect(screen.getByText('Patient correction (pending manual review):')).toHaveClass('font-bold');
  });
});