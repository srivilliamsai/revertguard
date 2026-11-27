import { expect, test, type Locator } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { expectLocalService, openWorkspace } from './helpers';

test.beforeAll(async ({ request }) => expectLocalService(request));

async function gapBetween(upper: Locator, lower: Locator) {
  const first = await upper.boundingBox();
  const second = await lower.boundingBox();
  if (!first || !second) throw new Error('Expected both cards to be rendered.');
  return second.y - (first.y + first.height);
}

test('recovery cards stay separated from recent incidents while scrolling', async ({ page }) => {
  await openWorkspace(page);
  for (let index = 0; index < 4; index++) {
    const response = await page.request.post('/api/incidents', {
      data: { description: 'Checkout health review ' + index, scenario: 'healthy' },
    });
    expect(response.status()).toBe(202);
  }

  const controls = page.getByRole('complementary', { name: 'Recovery controls' });
  const proposal = page.locator('section').filter({
    has: page.getByRole('heading', { name: 'Recovery proposal', exact: true }),
  });
  const deployment = page.locator('section').filter({
    has: page.getByRole('heading', { name: 'Deployment', exact: true }),
  });
  const recent = page.locator('section').filter({
    has: page.getByRole('heading', { name: 'Recent incidents', exact: true }),
  });

  for (const width of [1280, 844, 390]) {
    await page.setViewportSize({ width, height: 720 });
    await page.goto('/app');
    await expect(recent.getByRole('link').first()).toBeVisible();
    for (const offset of [0, 160, 320, 480]) {
      await page.evaluate((y) => window.scrollTo(0, y), offset);
      if (offset) expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
      await expect
        .poll(() => gapBetween(proposal, deployment), {
          message: 'Proposal and deployment spacing at ' + width + 'px width',
        })
        .toBeGreaterThanOrEqual(23);
      await expect
        .poll(() => gapBetween(controls, recent), {
          message:
            'Recent incidents spacing at ' + width + 'px width after ' + offset + 'px scroll',
        })
        .toBeGreaterThanOrEqual(23);
    }
    if (width === 1280) {
      await page.evaluate(() => window.scrollTo(0, 160));
      await mkdir('artifacts/screenshots', { recursive: true });
      await page.screenshot({ path: 'artifacts/screenshots/scroll-layout.png' });
    }
  }
});
