import { expect, type Page } from '@playwright/test';

export async function waitForIntakeReady(page: Page) {
  await expect(page.getByText('Loading session…')).toBeHidden({ timeout: 30_000 });
}

export async function waitForNewSessionForm(page: Page) {
  await waitForIntakeReady(page);
  await expect(page.getByRole('heading', { level: 1, name: 'New session' })).toBeVisible({ timeout: 30_000 });
}

export async function waitForConversation(page: Page) {
  await waitForIntakeReady(page);
  await expect(page.getByRole('button', { name: 'Send answer' })).toBeVisible({ timeout: 60_000 });
}

export async function waitForDoctorReview(page: Page) {
  const openSummary = page.getByRole('button', { name: 'Open physician summary' });
  const next = page.getByRole('button', { name: 'Start next patient' });
  await Promise.race([
    openSummary.waitFor({ state: 'visible', timeout: 120_000 }),
    next.waitFor({ state: 'visible', timeout: 120_000 }),
  ]);
  if (await openSummary.isVisible().catch(() => false)) {
    await openSummary.click();
  }
  await expect(next).toBeVisible({ timeout: 120_000 });
}

export async function waitForStopped(page: Page) {
  await expect(page.getByRole('heading', { name: 'Session stopped' })).toBeVisible();
}

export async function waitForPatientSummary(page: Page) {
  await expect(page.getByRole('button', { name: 'Send to the AI' })).toBeVisible({ timeout: 120_000 });
}

export async function waitForStepSurface(page: Page) {
  const send = page.getByRole('button', { name: 'Send answer' });
  const save = page.getByRole('button', { name: 'Save readings' });
  const sendAi = page.getByRole('button', { name: 'Send to the AI' });
  const next = page.getByRole('button', { name: 'Start next patient' });
  const stopped = page.getByRole('heading', { name: 'Session stopped' });
  const alert = page.getByRole('heading', { name: 'Stop and attend to the patient' });

  await Promise.race([
    send.waitFor({ state: 'visible', timeout: 120_000 }),
    save.waitFor({ state: 'visible', timeout: 120_000 }),
    sendAi.waitFor({ state: 'visible', timeout: 120_000 }),
    next.waitFor({ state: 'visible', timeout: 120_000 }),
    stopped.waitFor({ state: 'visible', timeout: 120_000 }),
    alert.waitFor({ state: 'visible', timeout: 120_000 }),
  ]);
}