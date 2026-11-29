import { beforeEach, describe, expect, it, vi } from 'vitest';

const fake = vi.hoisted(() => ({
  getUser: vi.fn(),
  removeUser: vi.fn().mockResolvedValue(undefined),
  signinRedirect: vi.fn().mockResolvedValue(undefined),
  signinRedirectCallback: vi.fn().mockResolvedValue({}),
  options: vi.fn(),
}));
vi.mock('oidc-client-ts', () => ({
  UserManager: class {
    constructor(options: unknown) {
      fake.options(options);
      return fake;
    }
  },
  WebStorageStateStore: class {},
}));

beforeEach(async () => {
  vi.resetModules();
  vi.clearAllMocks();
  const { configureRuntime } = await import('./runtime');
  configureRuntime({
    mode: 'cloud',
    region: 'us-east-1',
    authority: 'https://cognito-idp.us-east-1.amazonaws.com/us-east-1_test',
    registration: 'open',
    clientId: 'client123',
    authDomain: 'https://revertguard-test.auth.us-east-1.amazoncognito.com',
  });
});

describe('Cognito PKCE authentication', () => {
  it('uses code flow with PKCE and session-scoped storage', async () => {
    const { beginCloudSignIn } = await import('./cloudAuth');
    await beginCloudSignIn();
    expect(fake.options).toHaveBeenCalledWith(
      expect.objectContaining({
        response_type: 'code',
        disablePKCE: false,
        scope: 'openid email',
        automaticSilentRenew: false,
      }),
    );
    expect(fake.signinRedirect).toHaveBeenCalledOnce();
  });
  it('sends the access token rather than the ID token', async () => {
    fake.getUser.mockResolvedValue({
      expired: false,
      access_token: 'test-access-token',
      id_token: 'test-id-token',
    });
    const { cloudAccessToken } = await import('./cloudAuth');
    expect(await cloudAccessToken()).toBe('test-access-token');
  });
  it('discards an expired user instead of sending expired credentials', async () => {
    fake.getUser.mockResolvedValue({ expired: true, access_token: 'expired-test-token' });
    const { cloudAccessToken } = await import('./cloudAuth');
    expect(await cloudAccessToken()).toBeUndefined();
    expect(fake.removeUser).toHaveBeenCalledOnce();
  });
  it('consumes the OAuth callback once when mounted twice in StrictMode', async () => {
    const { finishCloudSignIn } = await import('./cloudAuth');
    await Promise.all([finishCloudSignIn(), finishCloudSignIn()]);
    expect(fake.signinRedirectCallback).toHaveBeenCalledOnce();
    expect(window.location.search).toBe('');
  });
});

it.each([
  ['/app/dashboard', '/app/dashboard'],
  [
    '/app/incidents/record-123?tab=details#activity',
    '/app/incidents/record-123?tab=details#activity',
  ],
  [
    '/app/projects/payments-dev/workspace/incidents/record-123',
    '/app/projects/payments-dev/workspace/incidents/record-123',
  ],
  ['https://other.example/app', '/app/dashboard'],
  ['//other.example/app', '/app/dashboard'],
  ['/app/../../outside', '/app/dashboard'],
  ['/application', '/app/dashboard'],
  ['/app/\\other.example', '/app/dashboard'],
  [undefined, '/app/dashboard'],
])('validates the app return path %s', async (input, expected) => {
  const { appReturnPath } = await import('./cloudAuth');
  expect(appReturnPath(input)).toBe(expected);
});

it('carries an exact incident return path through the single-use OIDC callback', async () => {
  const { beginCloudSignIn, finishCloudSignIn } = await import('./cloudAuth');
  const returnTo = '/app/projects/payments-dev/workspace/incidents/incident-123';
  await beginCloudSignIn(returnTo);
  expect(fake.signinRedirect).toHaveBeenCalledWith({ state: { returnTo } });
  fake.signinRedirectCallback.mockResolvedValueOnce({ state: { returnTo } });
  expect(await finishCloudSignIn()).toBe(returnTo);
  expect(await finishCloudSignIn()).toBe(returnTo);
  expect(fake.signinRedirectCallback).toHaveBeenCalledOnce();
});

it('discards an external path returned in OIDC state', async () => {
  const { finishCloudSignIn } = await import('./cloudAuth');
  fake.signinRedirectCallback.mockResolvedValueOnce({
    state: { returnTo: 'https://other.example/app' },
  });
  expect(await finishCloudSignIn()).toBe('/app/dashboard');
});

it('uses the managed signup endpoint with PKCE and the same protected return path', async () => {
  const { beginCloudSignIn } = await import('./cloudAuth');
  await beginCloudSignIn('/app/projects/cart', 'signup');
  expect(fake.options).toHaveBeenCalledWith(
    expect.objectContaining({
      disablePKCE: false,
      response_type: 'code',
      metadataSeed: {
        authorization_endpoint: 'https://revertguard-test.auth.us-east-1.amazoncognito.com/signup',
      },
    }),
  );
  expect(fake.signinRedirect).toHaveBeenCalledWith({ state: { returnTo: '/app/projects/cart' } });
  const { runtime, configureRuntime } = await import('./runtime');
  configureRuntime({ ...runtime, registration: 'closed' });
  await expect(beginCloudSignIn('/app', 'signup')).rejects.toThrow('closed');
});
