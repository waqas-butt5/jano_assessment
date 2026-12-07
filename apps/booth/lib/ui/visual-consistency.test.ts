import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');

describe('phase screen typography', () => {
  const files = [
    'components/phases/PatientSummary.tsx',
    'components/phases/DoctorReview.tsx',
    'components/phases/AlertScreen.tsx',
  ];
  const banned = [/text-\[1\.35rem\]/, /md:text-\[0\.9375rem\]/];

  it('avoids ad-hoc font sizes in key phase screens', () => {
    for (const file of files) {
      const src = readFileSync(path.join(root, file), 'utf8');
      for (const pattern of banned) {
        expect(src).not.toMatch(pattern);
      }
    }
  });
});