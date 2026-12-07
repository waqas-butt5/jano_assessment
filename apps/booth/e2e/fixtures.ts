import { test as base, expect } from '@playwright/test';
import { resetToIntake } from './helpers/booth-api';

export const test = base.extend<{ consoleErrors: string[] }>({
  consoleErrors: async ({ page }, use) => {
    const errors: string[] = [];
    page.on('console', (message) => {
      if (message.type() === 'error') errors.push(message.text());
    });
    page.on('pageerror', (error) => errors.push(error.message));
    await use(errors);
  },
});

test.beforeEach(async () => {
  await resetToIntake();
});

export { expect };

export function assertNoConsoleErrors(consoleErrors: string[]) {
  const ignored = consoleErrors.filter(
    (line) => !line.includes('favicon.ico') && !line.includes('Download the React DevTools'),
  );
  expect(ignored, `Unexpected browser console errors:\n${ignored.join('\n')}`).toEqual([]);
}