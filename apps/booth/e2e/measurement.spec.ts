import { assertNoConsoleErrors, expect, test } from './fixtures';
import { reachMeasurement } from './helpers/booth-api';

test.describe('Readings page', () => {
  test.beforeEach(async () => {
    await reachMeasurement();
  });

  test('shows measurement request and save control (UX-009)', async ({ page, consoleErrors }) => {
    await page.goto('/');
    await expect(page.getByRole('button', { name: 'Save readings' })).toBeVisible();
    await expect(page.getByText('Conversation so far')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Stop session' })).toBeVisible();
    assertNoConsoleErrors(consoleErrors);
  });

  test('requires a reason when readings are left blank', async ({ page, consoleErrors }) => {
    await page.goto('/');
    await page.getByRole('button', { name: 'Save readings' }).click();
    await expect(page.getByText('Add a reason for every reading you could not take')).toBeVisible();
    assertNoConsoleErrors(consoleErrors);
  });
});