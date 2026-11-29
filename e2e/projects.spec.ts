import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdir } from 'node:fs/promises';
import { expectLocalService, openWorkspace } from './helpers';

test.beforeAll(async ({ request }) => expectLocalService(request));

test('owned project setup, release history, failure signal and approved recovery', async ({
  page,
}) => {
  await openWorkspace(page);
  await page.getByRole('link', { name: 'Projects', exact: true }).click();
  await page.getByRole('button', { name: 'Connect project', exact: true }).click();
  await page.getByLabel('Project name').fill('Payments browser test');
  await page.getByLabel('Project ID', { exact: true }).fill('payments-browser-dev');
  await page.getByLabel('AWS account ID').fill('123456789012');
  await page.getByLabel('Lambda function name').fill('payments-browser-dev');
  await page.getByLabel('CloudWatch log group').fill('/aws/lambda/payments-browser-dev');
  await page.getByText('Optional failure signals', { exact: true }).click();
  await page.getByLabel('CloudWatch alarm name (optional)').fill('payments-errors');
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.getByRole('button', { name: 'Save connection', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Saved releases', exact: true })).toBeVisible();
  await expect(page.getByText('Local simulation.', { exact: true })).toBeVisible();
  await page.getByLabel('Release label').fill('Tested stable release');
  await page.getByLabel('Immutable release version').fill('8');
  await page.getByRole('button', { name: 'Save release', exact: true }).click();
  await page.getByRole('button', { name: 'Use as healthy release', exact: true }).click();
  await expect(page.getByText('Healthy recovery release', { exact: true })).toBeVisible();
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download setup plan', exact: true }).click();
  expect((await downloadPromise).suggestedFilename()).toBe(
    'payments-browser-dev-connection-plan.json',
  );
  await page.getByRole('button', { name: 'Simulate failed deployment', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toBeEnabled();
  await expect(page.getByRole('button', { name: 'New investigation', exact: true })).toBeVisible();
  await expect(page.getByLabel('What went wrong?')).toHaveCount(0);
  await page.getByRole('button', { name: 'Approve rollback', exact: true }).click();
  await expect(page.getByText('Healthy state restored.', { exact: true })).toBeVisible();
  await expect(page.getByText('v9 to v8 · 3 checks passed', { exact: true })).toBeVisible();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  const recordedUrl = page.url();
  await page.getByRole('link', { name: 'Manage project connection', exact: true }).click();
  await page.getByRole('button', { name: 'Pause connection', exact: true }).click();
  await expect(page.getByText('Paused', { exact: true })).toBeVisible();
  await page.goto(recordedUrl);
  await expect(page.getByRole('heading', { name: 'Recorded incident' })).toBeVisible();
  await expect(page.getByText('Healthy state restored.', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve rollback' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'New investigation' })).toHaveCount(0);
  await page.getByRole('link', { name: 'Manage project connection' }).click();
  await page.getByRole('button', { name: 'Resume connection', exact: true }).click();
  await expect(
    page.getByRole('button', { name: 'Simulate failed deployment', exact: true }),
  ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await mkdir('artifacts/screenshots', { recursive: true });
  await page.screenshot({ path: 'artifacts/screenshots/project-mobile.png', fullPage: true });
  const history = await page.request.get('/api/projects/payments-browser-dev/recovery/incidents');
  expect((await history.json()).some((row: { status: string }) => row.status === 'verified')).toBe(
    true,
  );
  const unrelated = await page.request.get('/api/incidents');
  expect(
    (await unrelated.json()).some((row: { description: string }) =>
      row.description.includes('payments-browser-dev'),
    ),
  ).toBe(false);
});

test('mobile project form stays readable on every supported platform', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openWorkspace(page);
  await page.getByRole('link', { name: 'Projects', exact: true }).click();
  await page.getByRole('button', { name: 'Connect project', exact: true }).click();
  const platform = page.getByRole('combobox', { name: 'Deployment platform' });
  await platform.click();
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await platform.press('Escape');
  for (const name of [
    'Lambda API',
    'ECS containers',
    'EC2 with CodeDeploy',
    'S3 website with CloudFront',
  ]) {
    await platform.click();
    await page.getByRole('option', { name, exact: true }).click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  }
});

for (const kind of ['ecs', 'codedeploy', 'cloudfront'] as const) {
  test(`mobile ${kind} recovery displays long release identifiers without overflow`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await openWorkspace(page);
    const id = `${kind}-browser-dev`;
    const connections = {
      ecs: { kind, cluster: 'development', service: id },
      codedeploy: { kind, application: id, deployment_group: 'development' },
      cloudfront: {
        kind,
        distribution_id: 'E1234567890ABC',
        origin_id: 'website',
        bucket: 'browser-development-releases',
        release_prefix: 'releases/',
      },
    };
    const versions = {
      ecs: 'arn:aws:ecs:us-east-1:123456789012:task-definition/browser-development:8',
      codedeploy: 's3://browser-development-releases/releases/app.zip?versionId=version8',
      cloudfront: '/releases/browser-development-version-eight',
    };
    const artifacts = {
      ecs: { health_version: 'v8', task_role_arn: null, execution_role_arn: null },
      codedeploy: {
        health_version: 'v8',
        s3_location: {
          bucket: 'browser-development-releases',
          key: 'releases/app.zip',
          version: 'version8',
          bundleType: 'zip',
          eTag: 'a'.repeat(32),
        },
      },
      cloudfront: { health_version: 'v8', manifest_version: 'manifest8', sha256: 'a'.repeat(64) },
    };
    const created = await page.request.post('/api/projects', {
      data: {
        id,
        name: `${kind} browser recovery`,
        environment: kind === 'codedeploy' ? 'staging' : 'development',
        account_id: '123456789012',
        connection: connections[kind],
        log_group: `/development/${id}`,
        health_checks: ['health', 'business', 'contract'].map((name) => ({
          name,
          transport: 'https',
          url: `https://example.com/${name}`,
          expected: { healthy: true },
        })),
      },
    });
    expect(created.status()).toBe(201);
    const response = await page.request.post(`/api/projects/${id}/releases`, {
      data: { label: 'Healthy release', version: versions[kind], artifact: artifacts[kind] },
    });
    expect(response.status()).toBe(201);
    const release = await response.json();
    expect(
      (
        await page.request.post(`/api/projects/${id}/healthy-release`, {
          data: { release_id: release.id, expected_revision: 1 },
        })
      ).status(),
    ).toBe(200);
    await page.goto(`/app/projects/${id}`);
    await page.getByRole('button', { name: 'Simulate failed deployment', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Approve rollback', exact: true })).toBeEnabled();
    await expect(
      page.getByRole('region', { name: 'Recovery proposal' }).getByText('Staging', { exact: true }),
    ).toHaveCount(kind === 'codedeploy' ? 1 : 0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    await page.getByRole('button', { name: 'Approve rollback', exact: true }).click();
    await expect(page.getByText('Healthy state restored.', { exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });
}
