import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import App from './App';
import { configureRuntime } from './runtime';
import type { Incident } from './types';
import regression from '../backend/tests/baselines/investigation-regression.json';

vi.mock('./cloudAuth', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./cloudAuth')>()),
  cloudAccessToken: async () => 'test-access-token',
}));

let client: QueryClient;

beforeEach(() => {
  configureRuntime({
    mode: 'cloud',
    region: 'us-east-1',
    authority: 'https://cognito-idp.us-east-1.amazonaws.com/us-east-1_test',
    authDomain: 'https://revertguard-test.auth.us-east-1.amazoncognito.com',
    clientId: 'testclient',
  });
});

afterEach(() => {
  cleanup();
  client?.clear();
  vi.unstubAllGlobals();
  configureRuntime({ mode: 'local' }, 'localhost');
});

function mount({ projectId, outage = false }: { projectId?: string; outage?: boolean } = {}) {
  const base = projectId ? `/app/projects/${projectId}/workspace` : '/app';
  const endpoint = projectId ? `/api/projects/${projectId}/recovery` : '/api';
  const incident = structuredClone(regression.incident.body) as Incident;
  incident.proposal!.expires_at = Date.now() / 1000 + 300;
  const state = {
    outage,
    requests: [] as { key: string | null; body: unknown }[],
  };
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });

  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      if (path === '/api/access-status') return json({ owner: 'alice', access: 'operator' });
      if (path === `/api/projects/${projectId}`)
        return json({ status: 'active', healthy_release_id: 'test-release' });
      if (path === `${endpoint}/stats`) return json(regression.stats.body);
      if (path === `${endpoint}/targets`) return json(regression.targets.body);
      if (path === `${endpoint}/incidents`) {
        if (init?.method !== 'POST') return json([]);
        state.requests.push({
          key: new Headers(init.headers).get('Idempotency-Key'),
          body: JSON.parse(String(init.body)),
        });
        if (state.requests.length === 1) throw new TypeError('Network unavailable.');
        return json(incident, 202);
      }
      if (path === `${endpoint}/incidents/${incident.id}`) {
        return json({
          ...incident,
          approval_gate: state.outage ? 'provider_unavailable' : undefined,
        });
      }
      throw new Error(`Unexpected test request to ${path}`);
    }),
  );
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[outage ? `${base}/incidents/${incident.id}` : base]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return state;
}

it.each([undefined, 'payments-dev'])(
  'retries the same investigation key after transport loss for %s',
  async (projectId) => {
    const state = mount({ projectId });
    const description = 'Checkout returned errors after deployment.';
    fireEvent.change(await screen.findByLabelText('What went wrong?'), {
      target: { value: description },
    });
    const submit = screen.getByRole('button', { name: 'Investigate incident' });
    fireEvent.click(submit);
    await screen.findByText('Network unavailable.');
    fireEvent.click(submit);
    await waitFor(() => expect(state.requests).toHaveLength(2));
    expect(state.requests[0].key).toMatch(/^[0-9a-f-]{36}$/);
    expect(state.requests[1]).toEqual(state.requests[0]);
    expect(state.requests[0].body).toEqual({ target_id: projectId ?? 'checkout-dev', description });
  },
);

it('keeps the proposal visible and disables decisions while AWS verification is impaired', async () => {
  const state = mount({ outage: true });
  expect(await screen.findByRole('heading', { name: 'Recovery proposal' })).toBeVisible();
  const approve = await screen.findByRole('button', { name: 'Approve rollback' });
  const reject = screen.getByRole('button', { name: 'Reject proposal' });
  expect(screen.getByText(/current AWS deployment could not be verified/i)).toBeVisible();
  expect(approve).toBeDisabled();
  expect(reject).toBeDisabled();
  state.outage = false;
  await act(() => client.invalidateQueries({ queryKey: ['incident'] }));
  await waitFor(() => expect(approve).toBeEnabled());
  expect(reject).toBeEnabled();
});
