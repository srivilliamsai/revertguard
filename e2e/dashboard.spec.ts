import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { readFile, mkdir } from 'node:fs/promises';
import { expectLocalService, investigate, openWorkspace } from './helpers';

let evidence: { stress_passed: number; stress_cases: unknown[] };
test.beforeAll(async ({ request }) => {
  await expectLocalService(request);
  evidence = JSON.parse(await readFile('web/evidence.generated.json', 'utf8'));
});

test('dashboard exposes the exact pending proposal without approving it', async ({ page }) => {
  await openWorkspace(page);
  await investigate(page);
  const incidentPath = new URL(page.url()).pathname;
  await page.getByRole('navigation').getByRole('link', { name: 'Dashboard', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Recovery dashboard' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toHaveCount(0);
  await page.locator(`a[href="${incidentPath}"]`).filter({ hasText: 'Review proposal' }).click();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toBeEnabled();
  await page.getByRole('button', { name: 'Reject proposal', exact: true }).click();
});

test('dashboard renders without probes and refreshes health only on request', async ({ page }) => {
  await openWorkspace(page);
  const operations: string[] = [];
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.startsWith('/api/'))
      operations.push(`${request.method()} ${new URL(request.url()).pathname}`);
  });
  await page.goto('/app/dashboard');
  await expect(page.getByRole('heading', { name: 'Your services' })).toBeVisible();
  expect(
    operations.filter((value) => value.includes('/targets') || value.startsWith('POST')),
  ).toEqual([]);
  await page.getByRole('button', { name: 'Check health', exact: true }).click();
  await expect(
    page.getByRole('status').filter({ hasText: 'health checks recorded' }),
  ).toBeVisible();
  expect(operations.filter((value) => value.startsWith('POST'))).toEqual([
    'POST /api/dashboard/health-refresh',
  ]);
  await expect(page.getByRole('button', { name: 'Check recorded', exact: true })).toBeDisabled();
});

test('history filtering and downloads use the redacted report contract', async ({ page }) => {
  await openWorkspace(page);
  await page.goto('/app/dashboard');
  await expect(page.getByRole('heading', { name: 'Incident history' })).toBeVisible();
  const filtered = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return (
      url.pathname === '/api/dashboard/incidents' && url.searchParams.get('status') === 'blocked'
    );
  });
  await page.getByRole('combobox', { name: 'Status', exact: true }).click();
  await page.getByRole('option', { name: 'Change prevented', exact: true }).click();
  const items = (await (await filtered).json()).items;
  await expect(
    page.getByRole('table', { name: 'Incident history' }).locator('tbody tr:not([hidden])'),
  ).toHaveCount(items.length);
  expect(items.every((row: { status: string }) => row.status === 'blocked')).toBe(true);
  const allDates = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === '/api/dashboard/incidents' && url.searchParams.get('range') === 'all';
  });
  await page.getByLabel('All dates', { exact: true }).check();
  expect((await allDates).ok()).toBe(true);
  const ready = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export', exact: true }).click();
  await page.getByRole('button', { name: 'JSON', exact: true }).click();
  const download = await ready;
  const content = await readFile((await download.path())!, 'utf8');
  const report = JSON.parse(content);
  expect(report.mode).toBe('local');
  for (const incident of report.incidents) {
    expect(incident).not.toHaveProperty('description');
    expect(incident).not.toHaveProperty('owner');
    expect(incident).not.toHaveProperty('action_hash');
    expect(incident).not.toHaveProperty('evidence');
  }
});

test('public evidence stays static, honest and accessible without a session', async ({ page }) => {
  const privateRequests: string[] = [];
  await page.route('**/api/**', (route) => {
    privateRequests.push(new URL(route.request().url()).pathname);
    return route.abort();
  });
  await page.goto('/proof');
  await expect(page.getByRole('heading', { name: 'Recovery evidence' })).toBeVisible();
  await expect(
    page.getByText(
      `${evidence.stress_passed} / ${evidence.stress_cases.length} blocked before the native harness`,
    ),
  ).toBeVisible();
  await expect(page.getByRole('img', { name: /Recorded RevertGuard AWS workspace/ })).toBeVisible();
  expect(privateRequests).toEqual([]);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
});

test('mobile dashboard fits the viewport and supports accessible navigation', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openWorkspace(page);
  await page.goto('/app/dashboard');
  await expect(page.getByRole('heading', { name: 'Your services' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await mkdir('artifacts/screenshots', { recursive: true });
  await page.screenshot({ path: 'artifacts/screenshots/dashboard-mobile.png', fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1100 });
  await page.screenshot({ path: 'artifacts/screenshots/dashboard-desktop.png', fullPage: true });
});
