import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import DashboardPage from './DashboardPage';
import App from './App';
import fixtureData from '../backend/tests/baselines/dashboard.json';
import evidence from './evidence.generated.json';
import type { components } from './generated/schema';

let client: QueryClient;
type DashboardFixture = components['schemas']['DashboardSnapshot'];
const fixture = fixtureData as DashboardFixture;
afterEach(() => {
  cleanup();
  client?.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
const response = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
function mount(data: DashboardFixture = structuredClone(fixture), failure = false) {
  const calls: { path: string; method: string; body?: string }[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ path: url, method: init?.method ?? 'GET', body: init?.body as string });
      if (failure) return response({ code: 'dashboard_busy', detail: 'Try again.' }, 503);
      if (url.startsWith('/api/dashboard/incidents?'))
        return response({ items: data.incidents, next_cursor: null, coverage: data.coverage });
      if (url === '/api/dashboard/health-refresh') return response({});
      if (url.startsWith('/api/dashboard?')) return response(data);
      throw new Error('Unexpected dashboard request');
    }),
  );
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DashboardPage
          session={{ owner: 'local-operator', display_name: 'Operator', mode: 'local' }}
          loading={false}
          onEnter={() => {}}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return calls;
}

it('renders measured data and unavailable metrics without probing targets', async () => {
  const calls = mount();
  await screen.findByRole('heading', { name: 'Your services' });
  expect(screen.getAllByText('Verified recoveries')[0]).toBeVisible();
  expect(screen.getAllByText('Unavailable').length).toBeGreaterThan(0);
  fireEvent.click(screen.getByText('Usage and analytics'));
  expect(screen.getByText(/Deterministic simulation/)).toBeVisible();
  expect(
    calls.every((call) => call.method === 'GET' && call.path.startsWith('/api/dashboard')),
  ).toBe(true);
});

it('health checks run only after an explicit click', async () => {
  const calls = mount();
  await screen.findByRole('heading', { name: 'Your services' });
  expect(calls.some((call) => call.method === 'POST')).toBe(false);
  fireEvent.click(screen.getByRole('button', { name: 'Check health' }));
  await screen.findByRole('status');
  await waitFor(() => expect(calls.filter((call) => call.method === 'POST')).toHaveLength(1));
  expect(JSON.parse(calls.find((call) => call.method === 'POST')!.body!)).toEqual({
    project_id: 'sandbox:checkout-dev',
  });
});

it('surfaces pending proposals through their exact incident link', async () => {
  const data: DashboardFixture = structuredClone(fixture);
  const item = {
    ...data.incidents[0],
    status: 'awaiting_approval',
    expires_at: Date.now() / 1000 + 180,
  };
  data.actions = [item];
  mount(data);
  const link = await screen.findByRole('link', { name: 'Review proposal' });
  expect(link).toHaveAttribute('href', item.href);
  expect(screen.queryByRole('button', { name: 'Approve rollback' })).not.toBeInTheDocument();
});

it('shows an error instead of invented zero metrics on read failure', async () => {
  mount(structuredClone(fixture), true);
  await screen.findByRole('alert');
  expect(screen.queryByText('Verified recoveries')).not.toBeInTheDocument();
});

it('the public evidence page makes no private API requests', async () => {
  const fetcher = vi.fn(() => Promise.reject(new Error('Public proof requested a private API')));
  vi.stubGlobal('fetch', fetcher);
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/proof']}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await screen.findByRole('heading', { name: 'Recovery evidence' });
  expect(
    screen.getByText(
      `${evidence.stress_passed} / ${evidence.stress_cases.length} blocked before the native harness`,
    ),
  ).toBeVisible();
  expect(fetcher).not.toHaveBeenCalled();
});

it('keeps unresolved reviews visible even when the short actions list omits them', async () => {
  const data = structuredClone(fixture);
  data.actions = [];
  data.incidents[0].status = 'needs_review';
  data.incidents[0].uncertain = true;
  mount(data);
  expect(await screen.findByRole('link', { name: 'Review incident' })).toHaveAttribute(
    'href',
    data.incidents[0].href,
  );
  expect(screen.queryByText('Nothing waiting on you')).not.toBeInTheDocument();
});
