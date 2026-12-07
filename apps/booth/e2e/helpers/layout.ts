import type { Page } from '@playwright/test';
import { expect } from '@playwright/test';

export const VIEWPORTS = [
  { width: 320, height: 720, label: 'mobile' },
  { width: 768, height: 900, label: 'tablet' },
  { width: 1024, height: 800, label: 'laptop' },
  { width: 1440, height: 900, label: 'wide' },
] as const;

export async function expectNoHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(() => {
    const doc = document.documentElement;
    return doc.scrollWidth > doc.clientWidth + 1;
  });
  expect(overflow, 'Page should not scroll horizontally').toBe(false);
}

export async function expectMinTouchTarget(page: Page, name: string | RegExp, min = 44) {
  const locator = page.getByRole('button', { name }).first();
  await expect(locator).toBeVisible();
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.width, `Button "${String(name)}" width`).toBeGreaterThanOrEqual(min - 2);
  expect(box!.height, `Button "${String(name)}" height`).toBeGreaterThanOrEqual(min - 2);
}