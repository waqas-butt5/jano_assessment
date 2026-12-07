// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MeasurementCard } from './MeasurementCard';

afterEach(() => {
  cleanup();
});

const REASON = 'Need a current blood pressure.';
const METRICS = ['bp_systolic', 'bp_diastolic'];

describe('MeasurementCard', () => {
  it('collects readings, requires a reason for blanks, and keeps values after an error', async () => {
    const onSubmit = vi.fn();
    const { rerender } = render(
      <MeasurementCard reason={REASON} metrics={METRICS} error={null} busy={false} onSubmit={onSubmit} />,
    );

    expect(screen.getByText(/AI requests readings/i)).toBeInTheDocument();
    expect(screen.getByText(REASON)).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Save readings' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Add a reason for every reading you could not take');
    expect(onSubmit).not.toHaveBeenCalled();

    await userEvent.type(screen.getByLabelText(/BP systolic/i), '148');
    await userEvent.type(screen.getByLabelText(/BP diastolic/i), '96');
    await userEvent.click(screen.getByRole('button', { name: 'Save readings' }));
    expect(onSubmit).toHaveBeenCalledWith(
      [
        { metric: 'bp_systolic', value: '148' },
        { metric: 'bp_diastolic', value: '96' },
      ],
      null,
    );

    onSubmit.mockClear();
    await userEvent.clear(screen.getByLabelText(/BP diastolic/i));
    await userEvent.type(screen.getByLabelText(/Reason a reading was not taken/i), 'Cuff failed');
    await userEvent.click(screen.getByRole('button', { name: 'Save readings' }));
    expect(onSubmit).toHaveBeenCalledWith(
      [
        { metric: 'bp_systolic', value: '148' },
        { metric: 'bp_diastolic', value: '' },
      ],
      'Cuff failed',
    );

    rerender(
      <MeasurementCard
        reason={REASON}
        metrics={METRICS}
        error="The AI service is not responding..."
        busy={false}
        onSubmit={onSubmit}
      />,
    );
    expect(screen.getByRole('alert')).toHaveTextContent('The AI service is not responding...');
    expect(screen.getByLabelText(/BP systolic/i)).toHaveValue(148);
  });
});