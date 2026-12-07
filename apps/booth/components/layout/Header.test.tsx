// @vitest-environment jsdom
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, expect, it } from 'vitest';
import { Header } from '@/components/layout/Header';

describe('Header', () => {
  it('shows brand lockup, header step progress, and demo mode without AI ready copy', () => {
    render(<Header phase="intake" mode="demo" />);
    const banner = screen.getByRole('banner');
    expect(banner).toHaveTextContent(/Jano/i);
    expect(banner).toHaveTextContent(/Booth intake/i);
    expect(screen.getByRole('navigation', { name: /session progress/i })).toBeInTheDocument();
    expect(screen.getByText(/Consent and details/i)).toHaveAttribute('aria-current', 'step');
    expect(screen.getByText('Demo mode')).toBeInTheDocument();
    expect(banner).not.toHaveTextContent(/AI service ready/i);
    expect(banner).not.toHaveTextContent(/The AI service is ready/i);
  });

  it('does not use large badge chrome for step labels', () => {
    const { container } = render(<Header phase="conversation" mode="demo" />);
    expect(container.querySelector('[class*="min-h-11"][class*="rounded-full"]')).toBeNull();
  });
});
