import { assertNoConsoleErrors, expect, test } from './fixtures';
import { reachConversation } from './helpers/booth-api';
import { gotoIntake } from './helpers/intake';
import { VIEWPORTS, expectMinTouchTarget, expectNoHorizontalScroll } from './helpers/layout';

test.describe('Responsive layout', () => {
  test('intake fits common viewports without horizontal scroll', async ({ page, consoleErrors }) => {
    for (const viewport of VIEWPORTS) {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await gotoIntake(page);
      await expectNoHorizontalScroll(page);
    }
    assertNoConsoleErrors(consoleErrors);
  });

  test('intake primary controls meet touch target size', async ({ page, consoleErrors }) => {
    await page.setViewportSize({ width: 320, height: 720 });
    await gotoIntake(page);
    await expectMinTouchTarget(page, 'Play: start session');
    assertNoConsoleErrors(consoleErrors);
  });

  test('conversation fits viewports with readable question and controls', async ({ page, consoleErrors }) => {
    await reachConversation();
    for (const viewport of VIEWPORTS) {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await page.goto('/');
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await expectNoHorizontalScroll(page);
      await expectMinTouchTarget(page, 'Send answer');
      await expectMinTouchTarget(page, 'Speak');
    }
    assertNoConsoleErrors(consoleErrors);
  });
});