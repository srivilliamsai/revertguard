import { afterEach, describe, expect, it, vi } from 'vitest';
import { configureRuntime } from './runtime';

afterEach(() => {
  configureRuntime({ mode: 'local' }, 'localhost');
  vi.unstubAllGlobals();
});
const cloud = {
  mode: 'cloud',
  region: 'us-east-1',
  authority: 'https://cognito-idp.us-east-1.amazonaws.com/us-east-1_test',
  clientId: 'client123',
  authDomain: 'https://revertguard-test.auth.us-east-1.amazoncognito.com',
};

describe('cloud configuration boundary', () => {
  it('rejects local authentication on a deployed hostname', () => {
    expect(() => configureRuntime({ mode: 'local' }, 'demo.cloudfront.net')).toThrow();
  });
  it.each([
    'http://example.com',
    'https://evil.example',
    'https://cognito-idp.us-east-1.amazonaws.com.evil.example/us-east-1_test',
  ])('rejects an unapproved OIDC issuer: %s', (authority) => {
    expect(() => configureRuntime({ ...cloud, authority })).toThrow();
  });
  it('accepts the deployment Cognito configuration', () => {
    expect(() => configureRuntime(cloud)).not.toThrow();
  });
  it('does not request or attach a token in local mode', async () => {
    const { api } = await import('./api');
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ mode: 'local' }) });
    vi.stubGlobal('fetch', fetch);
    await api('/session');
    expect(fetch.mock.calls[0][1].headers.has('Authorization')).toBe(false);
  });
});
