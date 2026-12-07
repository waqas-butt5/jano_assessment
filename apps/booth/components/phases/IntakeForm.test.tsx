// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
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
  it('groups consent and patient details into two section panels', () => {
    render(<IntakeForm busy={false} error={null} onStart={vi.fn()} />);
    expect(screen.getByRole('region', { name: 'Consent' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Patient details' })).toBeInTheDocument();
  });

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
    expect(screen.getByLabelText(/^Age/i)).toHaveValue(34);
    expect(onStart).not.toHaveBeenCalled();
  });

  it('clears the consent warning when both boxes are checked without another blur', async () => {
    render(<IntakeForm busy={false} error={null} onStart={vi.fn()} />);
    const voice = screen.getByRole('checkbox', { name: /voice being recorded/i });
    const assistant = screen.getByRole('checkbox', { name: /AI assistant/i });
    await userEvent.click(voice);
    fireEvent.blur(voice);
    expect(screen.getByText(/Confirm both consent statements to start/i)).toBeInTheDocument();
    await userEvent.click(assistant);
    expect(screen.queryByText(/Confirm both consent statements to start/i)).not.toBeInTheDocument();
  });

  it('forces pregnancy to not applicable for male patients', async () => {
    render(<IntakeForm busy={false} error={null} onStart={vi.fn()} />);
    await chooseSelectOption(/^Sex/i, 'Male');
    const pregnancy = screen.getByLabelText(/Pregnancy status/i);
    expect(pregnancy).toHaveTextContent(/Not applicable/i);
    expect(pregnancy).toBeDisabled();
  });

  it('does not show required errors after selecting sex and pregnancy or fixing blurred inputs', async () => {
    render(<IntakeForm busy={false} error={null} onStart={vi.fn()} />);
    const doctor = screen.getByLabelText(/Doctor confirming consent/i);
    const age = screen.getByLabelText(/^Age/i);
    fireEvent.blur(doctor);
    fireEvent.blur(age);
    expect(screen.getByText(/Enter the doctor's name or role/i)).toBeInTheDocument();
    expect(screen.getByText(/Enter age as a whole number/i)).toBeInTheDocument();

    await userEvent.type(doctor, 'Dr. Reyes');
    await userEvent.type(age, '29');
    expect(screen.queryByText(/Enter the doctor's name or role/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Enter age as a whole number/i)).not.toBeInTheDocument();

    await chooseSelectOption(/^Sex/i, 'Female');
    await chooseSelectOption(/Pregnancy status/i, 'Pregnant');
    expect(screen.queryByText(/Choose sex/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Choose pregnancy status/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});
