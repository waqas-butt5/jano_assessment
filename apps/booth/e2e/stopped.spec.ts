import { assertNoConsoleErrors, expect, test } from './fixtures';
import { fillIntakeForPlay, gotoIntake } from './helpers/intake';

test.describe('Stopped page', () => {
  test('confirms stop and returns to intake (UX-013)', async ({ page, consoleErrors }) => {
    await fillIntakeForPlay(page);
    await page.getByRole('button', { name: 'Play: start session' }).click();
    await expect(page.getByRole('button', { name: 'Stop session' })).toBeVisible();
    await page.getByRole('button', { name: 'Stop session' }).click();
    await page.getByRole('radio', { name: 'Patient left' }).click();
    await page.getByRole('button', { name: 'End session' }).click();
    await expect(page.getByRole('heading', { name: 'Session stopped' })).toBeVisible();
    await expect(page.getByText('What was said so far has been saved.')).toBeVisible();
    await page.getByRole('button', { name: 'Next patient' }).click();
    await gotoIntake(page);
    assertNoConsoleErrors(consoleErrors);
  });
});