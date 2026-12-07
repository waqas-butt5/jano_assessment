// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it } from 'vitest';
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
});