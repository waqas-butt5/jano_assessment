// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { cleanup, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { intakeView } from '@/lib/client/types';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { BoothApp } from '@/components/booth/BoothApp';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

beforeEach(() => {
  const health = { ai: 'up' as const, mode: 'demo' as const, message: 'The AI service is ready.' };
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      if (url.includes('/api/health')) {
        return new Response(JSON.stringify(health), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      if (url.includes('/api/sessions/current')) {
        return new Response(JSON.stringify(intakeView()), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      throw new Error(`Unexpected fetch: ${url}`);
    }),
  );
});

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');

describe('BoothApp shell', () => {
  it('shows the intake banner and the consent empty copy', async () => {
    render(<BoothApp />);
    expect(document.querySelector('main')).not.toBeNull();
    expect(screen.getByRole('banner')).toHaveTextContent(/Booth intake/i);
    const main = await screen.findByRole('main');
    expect(main).toHaveClass('page-main');
    const banner = screen.getAllByRole('banner')[0];
    expect(banner).toContainElement(screen.getByRole('navigation', { name: /session progress/i }));
    expect(screen.getByText(/1 Consent and details/i)).toHaveAttribute('aria-current', 'step');
    expect(banner).not.toHaveTextContent(/AI service ready/i);
    const form = screen.getByRole('form', { name: /new session/i });
    expect(form).toHaveTextContent(/Nothing is recorded until consent is confirmed/i);
  });

  it('keeps Jano colours in the theme file and out of the header', () => {
    const css = readFileSync(path.join(root, 'app/globals.css'), 'utf8');
    expect(css).toContain('#352546');
    expect(css).toContain('--primary:');
    const header = readFileSync(path.join(root, 'components/layout/Header.tsx'), 'utf8');
    expect(header).not.toContain('#352546');
    expect(header).not.toContain('bg-[#');
  });
});
