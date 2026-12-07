import { assertNoConsoleErrors, expect, test } from './fixtures';
import { reachPatientSummary } from './helpers/booth-api';

test.describe('Patient summary page', () => {
  test.beforeEach(async () => {
    await reachPatientSummary();
  });

  test('shows summary text and patient reply controls (UX-011)', async ({ page, consoleErrors }) => {
    await page.goto('/');
    await expect(page.getByText(/Version \d+/)).toBeVisible();
    await expect(page.getByRole('button', { name: 'Speak' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Send to the AI' })).toBeDisabled();
    assertNoConsoleErrors(consoleErrors);
  });
});