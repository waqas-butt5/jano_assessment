// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { StepProgress } from '@/components/layout/StepProgress';

afterEach(() => {
  cleanup();
});

describe('StepProgress', () => {
  it('marks the active step with numbered labels', () => {
    render(<StepProgress phase="intake" />);
    expect(screen.getByRole('navigation', { name: /session progress/i })).toBeInTheDocument();
    expect(screen.getByText(/1 Consent and details/i)).toHaveAttribute('aria-current', 'step');
  });

  it('highlights completed steps before the current phase', () => {
    const { container } = render(<StepProgress phase="conversation" />);
    expect(screen.getByText(/2 Conversation/i, { selector: '[aria-current="step"]' })).toBeInTheDocument();
    const consent = screen.getByText(/1 Consent and details/i);
    expect(consent.className).toMatch(/bg-secondary/);
    expect(container.querySelector('[class*="min-h-11"][class*="rounded-full"]')).toBeNull();
  });
});