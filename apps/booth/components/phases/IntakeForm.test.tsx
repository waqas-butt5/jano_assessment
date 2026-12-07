// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { IntakeForm } from './IntakeForm';

afterEach(() => {
  cleanup();
});

async function chooseSelectOption(label: RegExp, optionLabel: string) {
  await userEvent.click(screen.getByLabelText(label));
  await userEvent.click(screen.getByRole('option', { name: optionLabel }));
}

describe('IntakeForm', () => {
  it('blocks Play until consent and details are complete, and keeps values after a validation error', async () => {
    const onStart = vi.fn();
    render(<IntakeForm busy={false} error={null} onStart={onStart} />);
    const play = screen.getByRole('button', { name: 'Play: start session' });
    expect(play).toBeDisabled();
    await userEvent.click(play);
    expect(onStart).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('checkbox', { name: /voice being recorded/i }));
    await userEvent.click(screen.getByRole('checkbox', { name: /AI assistant/i }));
    await userEvent.type(screen.getByLabelText(/Doctor confirming consent/i), 'Dr. Reyes');
    await userEvent.type(screen.getByLabelText(/^Age/i), '34');
    await chooseSelectOption(/^Sex/i, 'Female');
    await chooseSelectOption(/Pregnancy status/i, 'Not pregnant');
    expect(play).toBeEnabled();
    await userEvent.type(screen.getByLabelText(/BP systolic/i), '120');
    await userEvent.click(play);
    expect(screen.getByRole('alert')).toHaveTextContent(/both numbers/i);
    expect(screen.getByLabelText(/^Age/i)).toHaveValue('34');
    expect(onStart).not.toHaveBeenCalled();
  });

  it('forces pregnancy to not applicable for male patients', async () => {
    render(<IntakeForm busy={false} error={null} onStart={vi.fn()} />);
    await chooseSelectOption(/^Sex/i, 'Male');
    const pregnancy = screen.getByLabelText(/Pregnancy status/i);
    expect(pregnancy).toHaveTextContent(/Not applicable/i);
    expect(pregnancy).toBeDisabled();
  });
});
