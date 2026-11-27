import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import App from './App';
import { operatorApi, setOperatorSession } from './session';
import type { Session } from './types';
import sessionFixture from '../backend/tests/baselines/session.json';
import dashboardFixture from '../backend/tests/baselines/dashboard.json';
import emptyFixture from '../backend/tests/baselines/validation.json';

let client: QueryClient;
afterEach(() => {
  cleanup();
  client?.clear();
  vi.unstubAllGlobals();
});

function mount({ route = '/app', pendingSession = false } = {}) {
  let finishInitialSession: () => void = () => {};
  const initialSession = new Promise<Response>((resolve) => {
    finishInitialSession = () => resolve(json(sessionFixture.anonymous_session.body, 401));
  });
  const state = { authenticated: true, newSessions: 0, pendingSession };
  function json(body: unknown, status = 200) {
    return new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      if (path === '/api/local/session' && init?.method === 'POST') {
        state.authenticated = true;
        state.newSessions++;
        return json(sessionFixture.signed_in.body);
      }
      if (path === '/api/session' && state.pendingSession) {
        state.pendingSession = false;
        return initialSession;
      }
      if (!state.authenticated) return json(sessionFixture.anonymous_session.body, 401);
      if (path === '/api/session') return json(sessionFixture.session.body);
      if (path.startsWith('/api/dashboard/incidents?'))
        return json({ items: [], coverage: dashboardFixture.coverage, next_cursor: null });
      if (path.startsWith('/api/dashboard?')) return json(dashboardFixture);
      if (path === '/api/targets') return json(emptyFixture.targets.body);
      if (path === '/api/stats') return json(emptyFixture.stats.body);
      if (path === '/api/incidents' && (!init?.method || init.method === 'GET')) return json([]);
      throw new Error('Unexpected regression request: ' + path);
    }),
  );
  client = new QueryClient({
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { state, finishInitialSession };
}

describe('Session expiry regressions', () => {
  it('ignores an older unauthorized response after the session has been replaced', async () => {
    client = new QueryClient();
    const currentSession = sessionFixture.session.body as Session;
    setOperatorSession(client, currentSession);
    let finishOldRequest: (response: Response) => void = () => {};
    vi.stubGlobal(
      'fetch',
      vi.fn(
        () =>
          new Promise<Response>((resolve) => {
            finishOldRequest = resolve;
          }),
      ),
    );
    const olderRequest = operatorApi(client, '/targets');
    setOperatorSession(client, currentSession);
    client.setQueryData(['targets'], emptyFixture.targets.body);
    finishOldRequest(
      new Response(JSON.stringify(sessionFixture.anonymous_session.body), { status: 401 }),
    );
    await expect(olderRequest).rejects.toMatchObject({ status: 401 });
    expect(client.getQueryData(['session'])).toEqual(currentSession);
    expect(client.getQueryData(['targets'])).toEqual(emptyFixture.targets.body);
  });

  it('clears expired authentication and private data, then starts a fresh session', async () => {
    const { state } = mount();
    await screen.findByLabelText('What went wrong?');
    await waitFor(() => expect(client.isFetching()).toBe(0));
    client.setQueryData(['incident', 'earlier-incident'], { private: 'previous session' });
    state.authenticated = false;
    await act(async () => {
      await client.invalidateQueries({ queryKey: ['targets'] });
    });
    await screen.findByRole('heading', { name: 'Open your workspace' });
    expect(client.getQueryData(['session'])).toBeNull();
    expect(client.getQueryData(['incident', 'earlier-incident'])).toBeUndefined();
    fireEvent.click(within(screen.getByRole('main')).getByRole('button', { name: 'Sign in' }));
    await screen.findByLabelText('What went wrong?');
    expect(state.newSessions).toBe(1);
  });

  it('revalidates the cached session when reopening from the overview', async () => {
    const { state } = mount({ route: '/' });
    await waitFor(() =>
      expect(client.getQueryData(['session'])).toEqual(sessionFixture.session.body),
    );
    state.authenticated = false;
    fireEvent.click(screen.getByRole('button', { name: 'Open dashboard' }));
    await screen.findByRole('heading', { name: 'Recovery dashboard' });
    expect(state.newSessions).toBe(1);
    expect(state.authenticated).toBe(true);
  });

  it('handles a 401 from incident submission without waiting for polling', async () => {
    const { state } = mount();
    fireEvent.change(await screen.findByLabelText('What went wrong?'), {
      target: { value: 'Checkout is failing.' },
    });
    state.authenticated = false;
    fireEvent.click(screen.getByRole('button', { name: 'Investigate incident' }));
    await screen.findByRole('heading', { name: 'Open your workspace' });
    expect(client.getQueryData(['session'])).toBeNull();
    fireEvent.click(within(screen.getByRole('main')).getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByLabelText('What went wrong?')).toHaveValue('Checkout is failing.');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('does not let an older session response overwrite a newly started session', async () => {
    const { state, finishInitialSession } = mount({ route: '/', pendingSession: true });
    fireEvent.click(screen.getByRole('button', { name: 'Open dashboard' }));
    await screen.findByRole('heading', { name: 'Recovery dashboard' });
    await act(async () => {
      finishInitialSession();
    });
    await waitFor(() => expect(client.isFetching()).toBe(0));
    expect(state.newSessions).toBe(1);
    expect(client.getQueryData(['session'])).toEqual(sessionFixture.session.body);
    expect(screen.queryByRole('heading', { name: 'Open your workspace' })).not.toBeInTheDocument();
  });
});
