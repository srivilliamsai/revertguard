import { expect, test, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdir } from 'node:fs/promises';
import { expectLocalService, incidentDescription } from './helpers';

test.use({ hasTouch: true, isMobile: true });
test.beforeAll(async ({ request }) => expectLocalService(request));

async function expectPageToFit(page: Page) {
  const size = await page.evaluate(() => ({
    content: document.documentElement.scrollWidth,
    viewport: window.innerWidth,
  }));
  expect(size.content).toBeLessThanOrEqual(size.viewport);
}

for (const width of [320, 375, 390, 430, 768]) {
  test('overview, workspace and proposal fit a ' + width + 'px screen', async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto('/');
    await expect(page.getByRole('heading', { name: 'A safer way back to healthy.' })).toBeVisible();
    await expectPageToFit(page);
    if (width === 390) {
      await mkdir('artifacts/screenshots', { recursive: true });
      await page.screenshot({ path: 'artifacts/screenshots/mobile-demo.png' });
    }
    await page.getByRole('button', { name: 'Open dashboard', exact: true }).tap();
    await page.getByRole('link', { name: 'Workspace', exact: true }).tap();
    await expect(page.getByLabel('What went wrong?')).toBeVisible();
    await expectPageToFit(page);
    await page.getByLabel('What went wrong?').fill(incidentDescription);
    await page.getByRole('button', { name: 'Investigate incident', exact: true }).tap();
    await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toBeEnabled();
    await expectPageToFit(page);
    if (width === 390) expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    await page.getByRole('link', { name: 'RevertGuard', exact: true }).tap();
    await expect(page.getByRole('heading', { name: 'A safer way back to healthy.' })).toBeVisible();
  });
}

test('touchscreen operator completes recovery on a phone', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('button', { name: 'Open dashboard', exact: true }).tap();
  await page.getByRole('link', { name: 'Workspace', exact: true }).tap();
  const description = page.getByLabel('What went wrong?');
  await expect(description).toBeVisible();
  await description.tap();
  await expect(description).toBeFocused();
  expect(
    await description.evaluate((element) => parseFloat(getComputedStyle(element).fontSize)),
  ).toBeGreaterThanOrEqual(16);
  await description.fill(incidentDescription);
  await page.getByRole('button', { name: 'Investigate incident', exact: true }).tap();
  const approve = page.getByRole('button', { name: 'Approve rollback', exact: true });
  await expect(approve).toBeEnabled();
  await expectPageToFit(page);
  const bounds = await approve.boundingBox();
  expect(bounds?.width).toBeGreaterThanOrEqual(44);
  expect(bounds?.height).toBeGreaterThanOrEqual(44);
  await approve.tap();
  await expect(page.getByText('Healthy state restored.')).toBeVisible();
  await expect(page.getByText('v13 to v12 · 3 checks passed')).toBeVisible();
  await expect(page.getByText('Healthy', { exact: true })).toBeVisible();
  await expectPageToFit(page);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await mkdir('artifacts/screenshots', { recursive: true });
  await page
    .getByRole('heading', { name: 'Incident recovery', exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'artifacts/screenshots/mobile-workspace.png', fullPage: true });
});
