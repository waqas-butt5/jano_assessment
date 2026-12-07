// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import BoothErrorBoundary from './error';
import { ErrorBanner } from '@/components/common/ErrorBanner';

afterEach(cleanup);

describe('BoothErrorBoundary', () => {
  it('renders a calm recovery panel and calls reset on click', async () => {
    const reset = vi.fn();
    render(<BoothErrorBoundary error={new Error('Boom')} reset={reset} />);
    expect(screen.getByRole('alert')).toHaveTextContent(/Something went wrong/i);
    await userEvent.click(screen.getByRole('button', { name: /Try again/i }));
    expect(reset).toHaveBeenCalledTimes(1);
  });
});

describe('ErrorBanner', () => {
  it('renders retry button disabled when busy and invokes onRetry', async () => {
    const onRetry = vi.fn();
    const { rerender } = render(
      <ErrorBanner id="session-error" message="AI offline" retryable busy onRetry={onRetry} />,
    );
    expect(screen.getByRole('alert')).toHaveAttribute('id', 'session-error');
    expect(screen.getByRole('button', { name: 'Retry' })).toBeDisabled();
    rerender(<ErrorBanner id="session-error" message="AI offline" retryable busy={false} onRetry={onRetry} />);
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
