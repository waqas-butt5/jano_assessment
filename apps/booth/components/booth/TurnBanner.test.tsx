// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it } from 'vitest';
import { TurnBanner } from '@/components/booth/TurnBanner';

afterEach(cleanup);

describe('TurnBanner', () => {
  it('renders a prominent status strip', () => {
    render(<TurnBanner turn="patient" />);
    const status = screen.getByRole('status');
    expect(status).toHaveTextContent("Patient's turn");
    expect(status.className).toMatch(/rounded-lg/);
  });

  it('visually distinguishes patient turns from doctor turns', () => {
    const { rerender } = render(<TurnBanner turn="patient" />);
    const patientClass = screen.getByRole('status').className;
    rerender(<TurnBanner turn="doctor" />);
    const doctorClass = screen.getByRole('status').className;
    expect(patientClass).not.toEqual(doctorClass);
  });
});
