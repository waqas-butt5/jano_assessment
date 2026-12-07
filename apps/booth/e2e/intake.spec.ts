import { assertNoConsoleErrors, expect, test } from './fixtures';
import { fillIntakeForPlay, gotoIntake } from './helpers/intake';

test.describe('Intake page', () => {
  test('shows empty intake and demo health (UX-001)', async ({ page, consoleErrors }) => {
    await gotoIntake(page);
    await expect(page.getByText('Nothing is recorded until consent is confirmed.')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Play: start session' })).toBeDisabled();
    await expect(page.getByText('Demo mode')).toBeVisible();
    assertNoConsoleErrors(consoleErrors);
  });

  test('keeps values on validation errors (UX-002)', async ({ page, consoleErrors }) => {
    await fillIntakeForPlay(page);
    await page.getByRole('textbox', { name: 'Age' }).fill('25');
    await page.getByRole('textbox', { name: /BP systolic/i }).fill('120');
    await page.getByRole('button', { name: 'Play: start session' }).click();
    await expect(page.getByText(/both numbers/i)).toBeVisible();
    await expect(page.getByRole('textbox', { name: 'Age' })).toHaveValue('25');
    assertNoConsoleErrors(consoleErrors);
  });

  test('starts a session from the form (UX-003)', async ({ page, consoleErrors }) => {
    await fillIntakeForPlay(page);
    await page.getByRole('button', { name: 'Play: start session' }).click();
    await expect(page.getByRole('heading', { level: 1 })).toContainText('API demo');
    await expect(page.getByRole('button', { name: 'Send answer' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Speak' })).toBeVisible();
    assertNoConsoleErrors(consoleErrors);
  });
});