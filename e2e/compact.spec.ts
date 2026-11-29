import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { readFileSync } from 'node:fs';
import type { components } from '../web/generated/schema';
const fixture = JSON.parse(
  readFileSync('backend/tests/baselines/dashboard.json', 'utf8'),
) as components['schemas']['DashboardSnapshot'];

async function dashboardFixture(
  page: import('@playwright/test').Page,
  count = 1,
  exhausted = false,
) {
  const data = structuredClone(fixture);
  const incidents = Array.from({ length: count }, (_, index) => ({
    ...data.incidents[0],
    id: `record-${index}`,
    description: `Recorded checkout issue ${index}`,
    href: `/app/incidents/record-${index}`,
  }));
  data.incidents = incidents;
  data.actions = [];
  data.metrics.investigations = count;
  data.metrics.verified = 0;
  data.metrics.blocked = count;
  if (exhausted) data.budget = { ...data.budget, remaining: 0, used: 11, limit: 11 };
  const paths: string[] = [];
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url());
    paths.push(url.pathname + url.search);
    if (url.pathname === '/api/session')
      return route.fulfill({
        json: { owner: 'fixture-operator', display_name: 'Operator', mode: 'local' },
      });
    if (url.pathname === '/api/dashboard') return route.fulfill({ json: data });
    if (url.pathname === '/api/dashboard/incidents') {
      expect(url.searchParams.get('limit')).toBe('10');
      const start = Number(url.searchParams.get('cursor') || 0);
      return route.fulfill({
        json: {
          items: incidents.slice(start, start + 10),
          next_cursor: start + 10 < count ? String(start + 10) : null,
          coverage: data.coverage,
        },
      });
    }
    return route.fulfill({ status: 503, json: { detail: 'Unexpected fixture request' } });
  });
  return paths;
}

test('compact dashboard keeps all history accessible in ten-record pages', async ({ page }) => {
  await dashboardFixture(page, 23);
  await page.goto('/app/dashboard');
  const rows = page
    .getByRole('table', { name: 'Incident history', exact: true })
    .locator('tbody tr:not([hidden])');
  await expect(rows).toHaveCount(10);
  await expect(rows.first()).toContainText('Recorded checkout issue 0');
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(rows).toHaveCount(10);
  await expect(rows.first()).toContainText('Recorded checkout issue 10');
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  await expect(rows).toHaveCount(3);
  await expect(page.getByRole('button', { name: 'Next', exact: true })).toBeDisabled();
  await rows.first().getByText('Recorded details', { exact: true }).click();
  await expect(page.getByRole('link', { name: 'View incident', exact: true })).toHaveAttribute(
    'href',
    '/app/incidents/record-20',
  );
  await page.getByRole('button', { name: 'Previous', exact: true }).click();
  await expect(rows.first()).toContainText('Recorded checkout issue 10');
  await page.getByRole('combobox', { name: 'Status', exact: true }).click();
  await page.getByRole('option', { name: 'Change prevented', exact: true }).click();
  await expect(page.getByText('Page 1 · up to 10 incidents per page')).toBeVisible();
});

test('one-service dashboard stays compact and makes exhaustion explicit', async ({ page }) => {
  await dashboardFixture(page, 1, true);
  for (const width of [1280, 1440, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto('/app/dashboard');
    await expect(page.getByText('Exhausted · existing records remain available')).toBeVisible();
    await expect(page.getByText('Nothing waiting on you')).toBeVisible();
    await expect(page.getByRole('table', { name: 'Services', exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
    const baselineHeight = width === 390 ? 3193 : 2241;
    expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThanOrEqual(
      baselineHeight * 0.6,
    );
    const health = await page.getByText('Degraded at last check', { exact: true }).boundingBox();
    if (width === 390) expect(health!.y + health!.height).toBeLessThan(844);
    const analytics = page
      .locator('details')
      .filter({ has: page.getByText('Usage and analytics', { exact: true }) });
    await expect(analytics).not.toHaveAttribute('open');
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  }
});

test('full recovery screenshot dialog supports keyboard close and returns focus', async ({
  page,
}) => {
  const requests: string[] = [];
  await page.route('**/api/**', (route) => {
    requests.push(route.request().url());
    return route.abort();
  });
  await page.goto('/proof/');
  const thumbnail = page.getByRole('button', { name: 'Open full recovery screenshot' });
  await thumbnail.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Close screenshot' })).toBeFocused();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).not.toBeVisible();
  await expect(thumbnail).toBeFocused();
  expect(requests).toEqual([]);
});

test('invalid advanced health-check JSON expands its section with a correction', async ({
  page,
}) => {
  await page.goto('/app/projects');
  await page.getByRole('main').getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.getByRole('button', { name: 'Connect project', exact: true }).click();
  await page.getByLabel('Project name').fill('Validation example');
  await page.getByLabel('Project ID', { exact: true }).fill('validation-example');
  await page.getByLabel('AWS account ID').fill('123456789012');
  await page.getByLabel('Lambda function name').fill('validation-example');
  await page.getByLabel('CloudWatch log group').fill('/aws/lambda/validation-example');
  const disclosure = page.getByText('Advanced health-check JSON', { exact: true });
  await disclosure.click();
  await page.getByLabel('Health and business checks').fill('{invalid');
  await disclosure.click();
  await page.getByRole('button', { name: 'Save connection', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Health-check JSON is invalid');
  await expect(page.getByLabel('Health and business checks')).toBeVisible();
});

test('dashboard loading and read failures never masquerade as an empty history', async ({
  page,
}) => {
  let phase: 'loading' | 'error' | 'empty' = 'loading';
  let releaseRead: () => void = () => {};
  await page.route('**/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/session')
      return route.fulfill({
        json: { owner: 'fixture-operator', display_name: 'Operator', mode: 'local' },
      });
    if (path === '/api/dashboard/incidents')
      return route.fulfill({ json: { items: [], next_cursor: null, coverage: fixture.coverage } });
    if (phase === 'loading')
      await new Promise<void>((resolve) => {
        releaseRead = resolve;
      });
    if (phase === 'error')
      return route.fulfill({ status: 503, json: { detail: 'Recorded data unavailable' } });
    return route.fulfill({ json: { ...fixture, projects: [], incidents: [], actions: [] } });
  });
  await page.goto('/app/dashboard');
  await expect(
    page.getByRole('status').filter({ hasText: 'Reading your recorded service data' }),
  ).toBeVisible();
  phase = 'error';
  releaseRead();
  await expect(page.getByRole('alert')).toContainText('Unable to load recorded service data');
  await expect(page.getByText('Verified recoveries', { exact: true })).toHaveCount(0);
  phase = 'empty';
  await page.reload();
  await expect(page.getByText('No services in this view.', { exact: false })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'No incidents in this view' })).toBeVisible();
});
