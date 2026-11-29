import { expect, test, type Locator } from '@playwright/test';
import { openWorkspace } from './helpers';

async function expectAlignedArrow(trigger: Locator) {
  const centered = await trigger.evaluate((element) => {
    const field = element.getBoundingClientRect();
    const arrow = element.querySelector('svg:last-child')!.getBoundingClientRect();
    return {
      centerOffset: Math.abs((field.top + field.bottom - arrow.top - arrow.bottom) / 2),
      inset: field.right - arrow.right,
    };
  });
  expect(centered.centerOffset).toBeLessThan(1);
  expect(centered.inset).toBeGreaterThanOrEqual(8);
}

async function expectWithinViewport(panel: Locator) {
  await expect(panel).toBeVisible();
  const bounds = await panel.evaluate((element) => {
    const { left, right, top, bottom } = element.getBoundingClientRect();
    return {
      left,
      top,
      rightGap: document.documentElement.clientWidth - right,
      bottomGap: innerHeight - bottom,
    };
  });
  for (const inset of Object.values(bounds)) expect(inset).toBeGreaterThanOrEqual(0);
}

test('dashboard dropdowns align and behave consistently on desktop and mobile', async ({
  page,
}) => {
  await openWorkspace(page);
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto('/app/dashboard');
    const period = page.getByRole('combobox', { name: 'Period', exact: true });
    const project = page.getByRole('combobox', { name: 'Project', exact: true });
    const status = page.getByRole('combobox', { name: 'Status', exact: true });
    const exportButton = page.getByRole('button', { name: 'Export', exact: true });
    for (const trigger of [period, project, exportButton, status])
      await expectAlignedArrow(trigger);

    await period.focus();
    await period.press('ArrowDown');
    const periodMenu = page.getByRole('listbox', { name: 'Period' });
    await expectWithinViewport(periodMenu);
    await expect(periodMenu.getByRole('option', { name: 'Last 7 days' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    await period.press('End');
    await period.press('Escape');
    await expect(period).toHaveText('Last 7 days');
    await expect(period).toBeFocused();
    await period.press('Home');
    await period.press('Enter');
    await expect(period).toHaveText('Last 24 hours');

    await project.click();
    const projectMenu = page.getByRole('listbox', { name: 'Project' });
    await expectWithinViewport(projectMenu);
    await projectMenu.getByRole('option', { name: 'Checkout API', exact: true }).click();
    await expect(project).toHaveText('Checkout API');
    await expect(projectMenu).toHaveCount(0);

    await expect(exportButton).toBeEnabled();
    await exportButton.click();
    const formats = page.getByRole('group', { name: 'Export formats' });
    await expectWithinViewport(formats);
    await exportButton.press('Tab');
    const csv = formats.getByRole('button', { name: 'CSV', exact: true });
    await expect(csv).toBeFocused();
    await csv.press('Escape');
    await expect(formats).toHaveCount(0);
    await expect(exportButton).toBeFocused();
    await expect(exportButton).toHaveAttribute('aria-expanded', 'false');

    await status.click();
    const statusMenu = page.getByRole('listbox', { name: 'Status' });
    await expectWithinViewport(statusMenu);
    await status.press('a');
    await status.press('p');
    await expect(status).toHaveAttribute('aria-activedescendant', /option-/);
    await status.press('Enter');
    await expect(status).toHaveText('Approval expired');
    await status.click();
    await page.getByRole('heading', { name: 'Incident history' }).click();
    await expect(statusMenu).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
      width,
    );
  }
});

test('project dropdowns preserve form values and reveal the chosen platform fields', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openWorkspace(page);
  await page.getByRole('link', { name: 'Projects', exact: true }).click();
  await page.getByRole('button', { name: 'Connect project', exact: true }).click();
  const platform = page.getByRole('combobox', { name: 'Deployment platform' });
  const environment = page.getByRole('combobox', { name: 'Environment', exact: true });
  for (const trigger of [platform, environment]) await expectAlignedArrow(trigger);
  await platform.click();
  await expectWithinViewport(page.getByRole('listbox', { name: 'Deployment platform' }));
  await page.getByRole('option', { name: 'S3 website with CloudFront', exact: true }).click();
  await expect(page.getByLabel('CloudFront distribution ID')).toBeVisible();
  await environment.click();
  await expectWithinViewport(page.getByRole('listbox', { name: 'Environment' }));
  await page.getByRole('option', { name: 'Staging', exact: true }).click();
  await expect(environment).toHaveText('Staging');
  expect(
    await environment.evaluate((el) => new FormData(el.closest('form')!).get('environment')),
  ).toBe('staging');
  await page.getByRole('button', { name: 'Close form', exact: true }).click();
  await page.getByRole('button', { name: 'Connect project', exact: true }).click();
  await expect(environment).toHaveText('Development');
});

test('evidence disclosures have a consistent right-side arrow', async ({ page }) => {
  await page.goto('/proof');
  const summary = page.locator('summary').filter({ hasText: 'Rules and architecture' });
  const arrow = () => summary.evaluate((el) => getComputedStyle(el, '::after').transform);
  const closed = await arrow();
  expect(closed).not.toBe('none');
  await summary.focus();
  await summary.press('Enter');
  await expect(
    page.getByRole('heading', { name: 'The recommendation and the authority are separate.' }),
  ).toBeVisible();
  expect(await arrow()).not.toBe(closed);
  await summary.press('Enter');
  await expect(summary.locator('..')).not.toHaveAttribute('open');
});
