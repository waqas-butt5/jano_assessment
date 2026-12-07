import { assertNoConsoleErrors, expect, test } from './fixtures';
import { reachDoctorReview } from './helpers/booth-api';

test.describe('Doctor review page', () => {
  test.beforeEach(async () => {
    await reachDoctorReview();
  });

  test('shows rating controls and next patient action (UX-012)', async ({ page, consoleErrors }) => {
    await page.goto('/');
    await expect(page.getByText('Accuracy, 1 poor to 5 fully accurate')).toBeVisible();
    await expect(page.getByRole('radio', { name: '4' })).toBeVisible();
    await expect(page.getByLabel("What's missing")).toBeVisible();
    await expect(page.getByRole('button', { name: 'Start next patient' })).toBeVisible();
    assertNoConsoleErrors(consoleErrors);
  });

  test('opens rating reminder before allowing skip', async ({ page, consoleErrors }) => {
    await page.goto('/');
    await page.getByRole('button', { name: 'Start next patient' }).click();
    await expect(page.getByRole('dialog')).toContainText(/Rate this summary before the next patient/i);
    assertNoConsoleErrors(consoleErrors);
  });
});