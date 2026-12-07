import { expect, type Page } from '@playwright/test';
import { metricById } from '@/lib/metrics';
import type { FlowScenario, RatingPlan } from '../scenarios/types';
import { fillIntakeFromData } from './intake';
import {
  waitForConversation,
  waitForDoctorReview,
  waitForNewSessionForm,
  waitForPatientSummary,
  waitForStepSurface,
  waitForStopped,
} from './wait-session';

const ANSWER_LABEL = 'What the AI will receive (edit if misheard)';
const CONFIRM = "Yes, that's correct";

async function sendConversationAnswer(page: Page, text: string) {
  const textarea = page.getByLabel(ANSWER_LABEL);
  await textarea.fill(text);
  await page.getByRole('button', { name: 'Send answer' }).click();
  await waitForStepSurface(page);
}

async function fillMeasurement(page: Page, readings: { metric: string; value: string }[], failureReason?: string) {
  await expect(page.getByRole('button', { name: 'Save readings' })).toBeVisible({ timeout: 60_000 });
  for (const row of readings) {
    const label = metricById(row.metric).label;
    const field = page.getByRole('textbox', { name: new RegExp(label, 'i') }).first();
    if (row.value) await field.fill(row.value);
  }
  if (failureReason) {
    await page.getByLabel('Reason a reading was not taken').fill(failureReason);
  }
  await page.getByRole('button', { name: 'Save readings' }).click();
  await waitForStepSurface(page);
}

async function sendSummaryReply(page: Page, text: string) {
  await waitForPatientSummary(page);
  const textarea = page.getByLabel(ANSWER_LABEL);
  await textarea.fill(text);
  const send = page.getByRole('button', { name: 'Send to the AI' });
  await expect(send).toBeEnabled({ timeout: 15_000 });
  await send.click();
  await waitForStepSurface(page);
}

async function completeRating(page: Page, plan: RatingPlan) {
  await waitForDoctorReview(page);
  if (plan.mode === 'full') {
    await page.locator(`#accuracy-${plan.accuracy}`).click();
    if (plan.missing) await page.getByLabel("What's missing").fill(plan.missing);
    if (plan.wrong) await page.getByLabel("What's wrong").fill(plan.wrong);
    if (plan.notes) await page.getByLabel('Notes').fill(plan.notes);
    await page.getByLabel('Who is rating').fill(plan.ratedBy);
    await page.getByRole('button', { name: 'Start next patient' }).click();
  } else {
    await page.getByLabel('Who is rating').fill(plan.ratedBy);
    await page.getByRole('button', { name: 'Start next patient' }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: 'Continue without rating' }).click();
    await expect(dialog).toBeHidden();
    await page.getByRole('button', { name: 'Start next patient' }).click();
  }
  await waitForNewSessionForm(page);
}

async function finishToDoctorReview(page: Page, scenario: FlowScenario) {
  if (await page.getByRole('button', { name: 'Start next patient' }).isVisible()) return;

  const onSummary = await page
    .getByRole('button', { name: 'Send to the AI' })
    .isVisible()
    .catch(() => false);
  if (onSummary) {
    const alreadyConfirmed = scenario.steps.some(
      (s) => s.kind === 'summary_reply' && s.text === CONFIRM,
    );
    if (!alreadyConfirmed) {
      await sendSummaryReply(page, CONFIRM);
    }
    return;
  }

  await waitForPatientSummary(page).catch(() => waitForDoctorReview(page));
  if (await page.getByRole('button', { name: 'Send to the AI' }).isVisible()) {
    const alreadyConfirmed = scenario.steps.some(
      (s) => s.kind === 'summary_reply' && s.text === CONFIRM,
    );
    if (!alreadyConfirmed) await sendSummaryReply(page, CONFIRM);
  }
}

export async function runFlowScenario(page: Page, scenario: FlowScenario) {
  await page.goto('/');
  await fillIntakeFromData(page, scenario.intake);
  await page.getByRole('button', { name: 'Play: start session' }).click();
  await waitForConversation(page);

  for (const step of scenario.steps) {
    if (step.kind === 'reload') {
      await page.reload();
      await waitForConversation(page);
      continue;
    }
    if (step.kind === 'answer') {
      await sendConversationAnswer(page, step.text);
      continue;
    }
    if (step.kind === 'command') {
      await sendConversationAnswer(page, step.text);
      continue;
    }
    if (step.kind === 'measurement') {
      await fillMeasurement(page, step.readings, step.failureReason);
      continue;
    }
    if (step.kind === 'summary_reply') {
      await sendSummaryReply(page, step.text);
      continue;
    }
    if (step.kind === 'stop') {
      await page.getByRole('button', { name: 'Stop session' }).click();
      const reasonLabel =
        step.reason === 'patient_exit'
          ? 'Patient left'
          : step.reason === 'consent_withdrawn'
            ? 'Consent withdrawn'
            : 'Staff stopped';
      await page.getByRole('radio', { name: reasonLabel }).click();
      await page.getByRole('button', { name: 'End session' }).click();
      await waitForStopped(page);
      await page.getByRole('button', { name: 'Next patient' }).click();
      await waitForNewSessionForm(page);
      return;
    }
  }

  if (scenario.rating) {
    await finishToDoctorReview(page, scenario);
    await completeRating(page, scenario.rating);
  }
}