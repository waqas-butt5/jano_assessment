import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');

describe('typography tokens', () => {
  it('extends tailwind fontSize with booth scale keys', () => {
    const config = readFileSync(path.join(root, 'tailwind.config.ts'), 'utf8');
    expect(config).toMatch(/display/);
    expect(config).toMatch(/caption/);
    expect(config).toMatch(/overline/);
  });

  it('defines panel layout utilities in globals.css', () => {
    const css = readFileSync(path.join(root, 'app/globals.css'), 'utf8');
    expect(css).toContain('.panel');
    expect(css).toContain('text-body');
    expect(css).toContain('text-rendering: optimizeLegibility');
  });
});