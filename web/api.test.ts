import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError } from './api';

afterEach(() => vi.unstubAllGlobals());
describe('API boundary', () => {
  it('uses same-origin credentials', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ mode: 'local' }) });
    vi.stubGlobal('fetch', fetch);
    expect(await api('/health')).toEqual({ mode: 'local' });
    expect(fetch).toHaveBeenCalledWith(
      '/api/health',
      expect.objectContaining({ credentials: 'same-origin' }),
    );
  });
  it('preserves the authoritative stale-proposal error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        json: async () => ({
          code: 'stale_deployment',
          detail: 'Deployment changed.',
        }),
      }),
    );
    await expect(api('/incidents/id/decision')).rejects.toMatchObject({
      status: 409,
      code: 'stale_deployment',
      message: 'Deployment changed.',
    });
  });
  it('does not render structured validation payloads as error text', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 422,
        json: async () => ({ detail: [{ input: 'private' }] }),
      }),
    );
    await expect(api('/incidents')).rejects.toEqual(
      new ApiError(422, 'request_failed', 'Please check the submitted fields.'),
    );
  });
});
