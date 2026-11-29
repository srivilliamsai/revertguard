import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const authority = 'https://cognito-idp.us-east-1.amazonaws.com/us-east-1_fixture';
const authDomain = 'https://revertguard-test.auth.us-east-1.amazoncognito.com';
const config = {
  mode: 'cloud',
  region: 'us-east-1',
  clientId: 'browser123',
  authority,
  authDomain,
  registration: 'open',
};

test.beforeEach(async ({ page }) => {
  await page.route('**/config.json', (route) => route.fulfill({ json: config }));
  await page.route(authority + '/**', (route) =>
    route.fulfill({
      headers: { 'Access-Control-Allow-Origin': '*' },
      json: {
        issuer: authority,
        authorization_endpoint: authDomain + '/oauth2/authorize',
        token_endpoint: authDomain + '/oauth2/token',
      },
    }),
  );
  await page.route(authDomain + '/**', (route) =>
    route.fulfill({
      contentType: 'text/html',
      body: '<title>Hosted authentication fixture</title>',
    }),
  );
});

test('public signup preserves the OAuth code challenge and closes when places run out', async ({
  page,
}) => {
  let status = 'full';
  await page.route('**/api/registration-status', (route) => route.fulfill({ json: { status } }));
  await page.goto('/');
  await expect(
    page.getByText('Registration is full. Existing users can still sign in.'),
  ).toBeVisible();
  await expect(page.getByRole('button', { name: 'Create account' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeEnabled();
  status = 'open';
  await page.reload();
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page).toHaveURL(new RegExp('/signup\\?'));
  const url = new URL(page.url());
  expect(url.origin).toBe(authDomain);
  expect(url.searchParams.get('response_type')).toBe('code');
  expect(url.searchParams.get('code_challenge_method')).toBe('S256');
  expect(url.searchParams.get('state')).toBeTruthy();
  expect(url.searchParams.get('code_challenge')).toBeTruthy();
});

for (const width of [390, 1440]) {
  test(`pending user sees only their access state at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 860 });
    await page.addInitScript(({ authority, clientId }) => {
      sessionStorage.setItem(
        'oidc.user:' + authority + ':' + clientId,
        JSON.stringify({
          access_token: 'local-test-fixture',
          token_type: 'Bearer',
          profile: { sub: 'fixture' },
          expires_at: Date.now() / 1000 + 3600,
        }),
      );
    }, config);
    const requests: string[] = [];
    await page.route('**/api/**', (route) => {
      const path = new URL(route.request().url()).pathname;
      requests.push(path);
      return path === '/api/access-status'
        ? route.fulfill({ json: { owner: 'fixture', access: 'pending' } })
        : route.abort();
    });
    await page.goto('/app/incidents/previous');
    await expect(page.getByRole('heading', { name: 'Waiting for owner approval' })).toBeVisible();
    await expect(
      page.getByRole('main').getByRole('button', { name: 'Sign out', exact: true }),
    ).toBeEnabled();
    await expect(page.getByRole('link', { name: 'Projects', exact: true })).toHaveCount(0);
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    expect([...new Set(requests)]).toEqual(['/api/access-status']);
    await page.getByRole('button', { name: 'Sign in again' }).click();
    await expect(page).toHaveURL(/\/oauth2\/authorize\?/);
    expect(new URL(page.url()).searchParams.get('prompt')).toBe('login');
  });
}
