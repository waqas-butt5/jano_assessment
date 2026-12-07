// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AlertScreen } from './AlertScreen';

afterEach(() => {
  cleanup();
});

describe('AlertScreen', () => {
  it('shows the urgent heading, level, and alert message without conversation controls', () => {
    render(
      <AlertScreen
        alert={{ level: 'L4', message: 'API demo alert; this is not a clinical assessment.' }}
        physicianSummaryText={null}
        statusMessage={null}
        polling
      />,
    );
    expect(screen.getByRole('heading', { level: 1, name: 'Stop and attend to the patient.' })).toBeInTheDocument();
    expect(screen.getByText('Level L4')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('API demo alert; this is not a clinical assessment.');
    expect(screen.queryByRole('button', { name: 'Send answer' })).not.toBeInTheDocument();
  });

  it('shows WaitingPanel while the physician summary is not ready', () => {
    render(
      <AlertScreen
        alert={{ level: 'L4', message: 'API demo alert; this is not a clinical assessment.' }}
        physicianSummaryText={null}
        statusMessage="The physician summary is being prepared."
        polling
      />,
    );
    expect(screen.getByRole('status')).toHaveTextContent('The physician summary is being prepared.');
  });

  it('renders the clinical reason card and a working Retry button when polling fails', async () => {
    const onRetry = vi.fn();
    render(
      <AlertScreen
        alert={{ level: 'L4', message: 'Chest pain reported.' }}
        physicianSummaryText={null}
        statusMessage={null}
        polling={false}
        error={{ message: 'Polling failed', retryable: true }}
        onRetry={onRetry}
      />,
    );
    expect(screen.getByText(/Reason given by the AI/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});