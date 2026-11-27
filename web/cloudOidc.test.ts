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
