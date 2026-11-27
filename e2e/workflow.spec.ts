import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdir } from 'node:fs/promises';
import { expectLocalService, investigate, openWorkspace } from './helpers';

test.beforeAll(async ({ request }) => expectLocalService(request));

test('an expired browser session can reopen the workspace without reloading', async ({ page }) => {
  await openWorkspace(page);
  await page.context().clearCookies();
  await expect(page.getByRole('heading', { name: 'Open your workspace' })).toBeVisible();
  await page.getByRole('main').getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByLabel('What went wrong?')).toBeVisible();
  await investigate(page);
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toBeEnabled();
});

test('operator investigates, approves, and verifies a recovery', async ({ page }) => {
  await openWorkspace(page);
  await investigate(page);
  await page.getByRole('button', { name: 'Approve rollback', exact: true }).click();
  await expect(page.getByText('Healthy state restored.')).toBeVisible();
  await expect(page.getByText('v13 to v12 · 3 checks passed')).toBeVisible();
  await expect(page.getByText('Healthy', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toHaveCount(0);
  await mkdir('artifacts/screenshots', { recursive: true });
  await page
    .getByRole('heading', { name: 'Incident recovery', exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({ path: 'artifacts/screenshots/workspace.png', fullPage: true });
});

test('the workspace surfaces a pending proposal without starting another investigation', async ({
  page,
}) => {
  await openWorkspace(page);
  await investigate(page);
  const incidentUrl = page.url();
  const before = (await (await page.request.get('/api/incidents')).json()).length;
  await page.getByRole('navigation').getByRole('link', { name: 'Workspace', exact: true }).click();
  await expect(page).toHaveURL('/app');
  await expect(page.getByRole('heading', { name: 'Recovery needs approval' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Review proposal', exact: true }).click();
  await expect(page).toHaveURL(incidentUrl);
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toBeEnabled();
  expect((await (await page.request.get('/api/incidents')).json()).length).toBe(before);
});

test('a newer deployment invalidates pending approval', async ({ page }) => {
  await openWorkspace(page);
  await investigate(page);
  expect((await page.request.post('/api/local/deployment/advance')).ok()).toBe(true);
  await expect(page.getByText('Change prevented', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toHaveCount(0);
});

test('a healthy service does not offer an unnecessary recovery', async ({ page }) => {
  await openWorkspace(page);
  const response = await page.request.post('/api/incidents', {
    data: { description: 'Check whether checkout needs recovery.', scenario: 'healthy' },
  });
  expect(response.status()).toBe(202);
  const { id } = await response.json();
  await page.goto('/app/incidents/' + id);
  await expect(page.getByText('No change needed', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'No recovery proposed' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toHaveCount(0);
});

test('overview and workspace pass accessibility checks', async ({ page }) => {
  await page.goto('/');
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await mkdir('artifacts/screenshots', { recursive: true });
  await page.screenshot({ path: 'artifacts/screenshots/demo.png', fullPage: true });
  await page.getByRole('button', { name: 'Open dashboard', exact: true }).click();
  await page.getByRole('link', { name: 'Workspace', exact: true }).click();
  await expect(page.getByLabel('What went wrong?')).toBeVisible();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
});

test('mobile layout keeps the workflow within the viewport', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openWorkspace(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
});

test('expired approval cannot be used from the interface', async ({ page }) => {
  await openWorkspace(page);
  await investigate(page);
  const id = page.url().split('/').at(-1);
  expect((await page.request.post('/api/local/incidents/' + id + '/expire')).ok()).toBe(true);
  await expect(page.getByText('Approval expired', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toHaveCount(0);
});

test('operator can reject a proposed change', async ({ page }) => {
  await openWorkspace(page);
  await investigate(page);
  await page.getByRole('button', { name: 'Reject proposal', exact: true }).click();
  await expect(page.getByText('Change rejected', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toHaveCount(0);
});

test('product navigation and workspace omit development tools', async ({ page }) => {
  await openWorkspace(page);
  const nav = page.getByRole('navigation', { name: 'Main navigation' });
  await expect(nav.getByRole('link')).toHaveText(['Dashboard', 'Workspace', 'Projects']);
  await expect(page.getByText('Local demo', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Local scenario')).toHaveCount(0);
  await expect(
    page.getByText(
      /Rules & tests|Local failure drills|npm run|Cloud verification pending|MODEL PROPOSES|BACKEND ENFORCES/,
    ),
  ).toHaveCount(0);
  await page.goto('/proof');
  await expect(page).toHaveURL('/proof');
  await expect(page.getByRole('heading', { name: 'Recovery evidence' })).toBeVisible();
});
