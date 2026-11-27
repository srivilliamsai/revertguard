import { expect, test } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { expectLocalService, investigate, openWorkspace } from './helpers';

test.beforeAll(async ({ request }) => expectLocalService(request));

test('built production preview starts and restores an operator session', async ({ page }) => {
  await openWorkspace(page);
  await page.reload();
  await expect(page.getByLabel('What went wrong?')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Sign out', exact: true })).toBeVisible();
});

test('built production preview completes an approved recovery', async ({ page }) => {
  await openWorkspace(page);
  await investigate(page);
  await page.getByRole('button', { name: 'Approve rollback', exact: true }).click();
  await expect(page.getByText('Healthy state restored.')).toBeVisible();
  await expect(page.getByText('Healthy', { exact: true })).toBeVisible();
  await mkdir('artifacts/screenshots', { recursive: true });
  await page.screenshot({ path: 'artifacts/screenshots/preview-workspace.png', fullPage: true });
});
