import { expect, type APIRequestContext, type Page } from '@playwright/test';

export const incidentDescription = 'Checkout is returning errors after the latest deployment.';

export async function expectLocalService(request: APIRequestContext) {
  await expect
    .poll(async () => {
      try {
        return await (await request.get('/api/health')).json();
      } catch {
        return {};
      }
    })
    .toMatchObject({ application: 'revertguard', mode: 'local', aws_connected: false });
}

export async function openWorkspace(page: Page) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Open dashboard', exact: true }).click();
  await expect(page).toHaveURL(/\/app\/dashboard$/);
  await page.getByRole('link', { name: 'Workspace', exact: true }).click();
  await expect(page.getByLabel('What went wrong?')).toBeVisible();
}

export async function investigate(page: Page) {
  await page.getByLabel('What went wrong?').fill(incidentDescription);
  await page.getByRole('button', { name: 'Investigate incident', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toBeEnabled();
}
