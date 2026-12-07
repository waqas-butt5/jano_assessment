import type { Page } from '@playwright/test';
import { expect } from '@playwright/test';
import { metricById } from '@/lib/metrics';
import type { IntakeData } from '../scenarios/types';
import { resetToIntake } from './booth-api';
import { waitForIntakeReady, waitForNewSessionForm } from './wait-session';

const SEX_LABEL: Record<IntakeData['sex'], string> = {
  F: 'Female',
  M: 'Male',
  other: 'Other',
  unknown: 'Not provided',
};

const PREGNANCY_LABEL: Record<IntakeData['pregnancyStatus'], string> = {
  not_pregnant: 'Not pregnant',
  pregnant: 'Pregnant',
  not_applicable: 'Not applicable',
  prefer_not_to_say: 'Prefer not to say',
};

export async function gotoIntake(page: Page) {
  for (let attempt = 0; attempt < 3; attempt++) {
    await page.goto('/');
    await page.waitForLoadState('networkidle');
    await waitForIntakeReady(page);
    const onIntake = await page.getByRole('heading', { level: 1, name: 'New session' }).isVisible();
    if (onIntake) break;
    await resetToIntake();
  }
  await waitForNewSessionForm(page);
  await expect(page.getByRole('button', { name: 'Play: start session' })).toBeVisible();
}

export async function fillIntakeFromData(page: Page, data: IntakeData) {
  await gotoIntake(page);
  await page.getByRole('checkbox', { name: /voice being recorded/i }).check();
  await page.getByRole('checkbox', { name: /AI assistant/i }).check();
  await page.getByRole('textbox', { name: 'Doctor confirming consent' }).fill(data.confirmedBy);
  await page.getByRole('textbox', { name: 'Age' }).fill(String(data.age));
  await page.getByRole('combobox', { name: 'Sex' }).click();
  await page.getByRole('option', { name: SEX_LABEL[data.sex], exact: true }).click();
  if (data.sex !== 'M') {
    await page.getByRole('combobox', { name: 'Pregnancy status' }).click();
    await page.getByRole('option', { name: PREGNANCY_LABEL[data.pregnancyStatus], exact: true }).click();
  }
  if (data.speechLanguage === 'fil-PH') {
    await page.getByRole('combobox', { name: 'Speech language' }).click();
    await page.getByRole('option', { name: 'Filipino', exact: true }).click();
  }
  for (const row of data.readings) {
    const label = metricById(row.metric).label;
    await page.getByRole('textbox', { name: new RegExp(label, 'i') }).fill(row.value);
  }
}

export async function fillIntakeForPlay(page: Page) {
  await gotoIntake(page);
  await page.getByRole('checkbox', { name: /voice being recorded/i }).check();
  await page.getByRole('checkbox', { name: /AI assistant/i }).check();
  await page.getByRole('textbox', { name: 'Doctor confirming consent' }).fill('Dr. E2E');
  await page.getByRole('textbox', { name: 'Age' }).fill('40');
  await page.getByRole('combobox', { name: 'Sex' }).click();
  await page.getByRole('option', { name: 'Female' }).click();
  await page.getByRole('combobox', { name: 'Pregnancy status' }).click();
  await page.getByRole('option', { name: 'Not pregnant' }).click();
}