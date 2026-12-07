import { readdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

function files(dir: string): string[] {
  return readdirSync(dir).flatMap(name => {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) return files(full);
    return full.endsWith('.ts') ? [full] : [];
  });
}

describe('AI path fence', () => {
  it('keeps /testing/ calls in testing.ts and /v1/ calls in v1.ts', () => {
    for (const file of files('server')) {
      if (file.endsWith('.test.ts')) continue;
      const text = readFileSync(file, 'utf8');
      if (!file.endsWith('testing.ts')) expect(text, file).not.toContain('/testing/');
      if (!file.endsWith(`${path.sep}v1.ts`) && !file.endsWith('/v1.ts')) expect(text, file).not.toContain('/v1/');
    }
    const names = files('server');
    expect(names.some(file => file.endsWith('testing.ts'))).toBe(true);
    expect(names.some(file => file.endsWith(`${path.sep}v1.ts`) || file.endsWith('/v1.ts'))).toBe(true);
  });
});