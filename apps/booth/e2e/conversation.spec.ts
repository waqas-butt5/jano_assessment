import { assertNoConsoleErrors, expect, test } from './fixtures';
import { reachConversation } from './helpers/booth-api';

test.describe('Conversation page', () => {
  test.beforeEach(async () => {
    await reachConversation();
  });

  test('renders question, transcript, and primary controls (UX-005)', async ({ page, consoleErrors }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toContainText('API demo');
    await expect(page.getByRole('button', { name: 'Send answer' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Speak' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Stop session' })).toBeVisible();
    assertNoConsoleErrors(consoleErrors);
  });

  test('sends a typed answer without losing the transcript', async ({ page, consoleErrors }) => {
    await page.goto('/');
    const textarea = page.getByLabel('What the AI will receive (edit if misheard)');
    await textarea.fill('I have had a mild cough for two days.');
    await page.getByRole('button', { name: 'Send answer' }).click();
    await expect(page.getByText('I have had a mild cough for two days.')).toBeVisible();
    assertNoConsoleErrors(consoleErrors);
  });
});