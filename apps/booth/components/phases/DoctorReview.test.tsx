// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DoctorReview } from './DoctorReview';

afterEach(() => {
  cleanup();
});

describe('DoctorReview', () => {
  it('asks once before saving an unrated session', async () => {
    const onFinish = vi.fn();
    render(
      <DoctorReview
        text={'## Patient profile\n\n- Age: 34 years'}
        alert={null}
        reminderShown={false}
        busy={false}
        error={null}
        onFinish={onFinish}
      />,
    );
    expect(screen.getByRole('heading', { level: 2, name: 'Patient profile' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Start next patient' }));
    expect(screen.getByRole('dialog')).toHaveTextContent(/Rate this summary before the next patient/i);
    expect(onFinish).not.toHaveBeenCalled();
  });

  it('sends a complete rating', async () => {
    const onFinish = vi.fn();
    render(
      <DoctorReview
        text={'## Subjective\n\nCough.'}
        alert={{ level: 'L4', message: 'Stop.' }}
        reminderShown={false}
        busy={false}
        error={null}
        onFinish={onFinish}
      />,
    );
    await userEvent.click(screen.getByRole('radio', { name: '4' }));
    await userEvent.type(screen.getByLabelText(/What's missing/i), 'Sick contacts');
    await userEvent.type(screen.getByLabelText(/Who is rating/i), 'Dr. Reyes');
    await userEvent.click(screen.getByRole('button', { name: 'Start next patient' }));
    expect(onFinish).toHaveBeenCalledWith({
      accuracy: 4,
      missing: 'Sick contacts',
      wrong: '',
      notes: '',
      ratedBy: 'Dr. Reyes',
      skip: false,
    });
  });

  it('calls onFinish with skip after Continue without rating in the dialog', async () => {
    const onFinish = vi.fn();
    render(
      <DoctorReview
        text={'## Subjective\n\nCough.'}
        alert={null}
        reminderShown={false}
        busy={false}
        error={null}
        onFinish={onFinish}
      />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Start next patient' }));
    await userEvent.click(screen.getByRole('button', { name: 'Continue without rating' }));
    expect(onFinish).toHaveBeenCalledWith({
      accuracy: null,
      missing: '',
      wrong: '',
      notes: '',
      ratedBy: '',
      skip: true,
    });
  });

  it('skips rating immediately after the reminder was shown', async () => {
    const onFinish = vi.fn();
    render(
      <DoctorReview
        text={'## Subjective\n\nCough.'}
        alert={null}
        reminderShown
        busy={false}
        error={null}
        onFinish={onFinish}
      />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Start next patient' }));
    expect(onFinish).toHaveBeenCalledWith({
      accuracy: null,
      missing: '',
      wrong: '',
      notes: '',
      ratedBy: '',
      skip: true,
    });
  });
});