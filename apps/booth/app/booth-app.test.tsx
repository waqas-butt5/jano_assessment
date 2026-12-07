// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { cleanup, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { afterEach, describe, expect, it } from 'vitest';
import { BoothApp } from './booth-app';

afterEach(() => {
  cleanup();
});

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

describe('BoothApp shell', () => {
  it('shows the intake banner and the consent empty copy', () => {
    render(<BoothApp />);
    expect(document.querySelector('main')).not.toBeNull();
    expect(screen.getByRole('banner')).toHaveTextContent(/Booth intake/i);
    const form = screen.getByRole('form', { name: /new session/i });
    expect(form).toHaveTextContent(/Nothing is recorded until consent is confirmed/i);
  });

  it('keeps Jano colours in the theme file and out of the header', () => {
    const css = readFileSync(path.join(root, 'app/globals.css'), 'utf8');
    expect(css).toContain('#352546');
    expect(css).toContain('--primary:');
    const header = readFileSync(path.join(root, 'components/Header.tsx'), 'utf8');
    expect(header).not.toContain('#352546');
    expect(header).not.toContain('bg-[#');
  });
});
