import { defineConfig } from 'vitest/config';
import path from 'node:path';

export default defineConfig({
  esbuild: { jsx: 'automatic' },
  resolve: { alias: { '@': path.resolve('.') } },
  css: { postcss: { plugins: [] } },
  test: {
    include: ['server/**/*.test.ts', 'lib/**/*.test.ts', 'lib/**/*.test.tsx', 'validations/**/*.test.ts', 'components/**/*.test.tsx', 'app/**/*.test.tsx'],
    setupFiles: ['./vitest.setup.ts'],
  },
});