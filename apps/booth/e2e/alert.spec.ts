import { assertNoConsoleErrors, expect, test } from './fixtures';
import { reachAlert } from './helpers/booth-api';

test.describe('Alert page', () => {
  test.beforeEach(async () => {
    await reachAlert();
  });

  test('replaces conversation with urgent alert (UX-010)', async ({ page, consoleErrors }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1, name: 'Stop and attend to the patient.' })).toBeVisible();
    await expect(page.getByRole('alert').filter({ hasText: 'API demo alert' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Send answer' })).toHaveCount(0);
    assertNoConsoleErrors(consoleErrors);
  });
});