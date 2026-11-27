import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import App from './App';
import type { Deployment, Incident } from './types';
import regression from '../backend/tests/baselines/investigation-regression.json';
import injection from '../backend/tests/baselines/investigation-injection.json';
import healthy from '../backend/tests/baselines/investigation-healthy.json';
import dependency from '../backend/tests/baselines/investigation-dependency.json';
import approved from '../backend/tests/baselines/decision-approved.json';
import rejected from '../backend/tests/baselines/decision-rejected.json';
import expired from '../backend/tests/baselines/decision-expired.json';
import stale from '../backend/tests/baselines/decision-stale.json';
import session from '../backend/tests/baselines/session.json';
import validation from '../backend/tests/baselines/validation.json';

type ResponseFixture = { status: number; body: unknown };
type StateFixture = {
  incident: ResponseFixture;
  targets: ResponseFixture;
  stats: ResponseFixture;
};
type Mutation = {
  path: string;
  method: string;
  body: unknown;
  headers: Record<string, string>;
  credentials: RequestCredentials | undefined;
};

const description = 'Checkout is returning errors after the latest deployment.';
const requestKey = '00000000-0000-4000-8000-000000000001';
let client: QueryClient;
let unexpectedRequests: string[];

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-11-22T09:00:00Z'));
  vi.spyOn(crypto, 'randomUUID').mockReturnValue(requestKey);
  unexpectedRequests = [];
});

afterEach(() => {
  cleanup();
  client?.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.useRealTimers();
  expect(unexpectedRequests).toEqual([]);
});

function mount({
  route = '/app',
  fixture = validation,
  incident,
  authenticated = true,
}: {
  route?: string;
  fixture?: Pick<StateFixture, 'targets' | 'stats'>;
  incident?: Incident;
  authenticated?: boolean;
} = {}) {
  const state = {
    incident: structuredClone(incident),
    targets: structuredClone(fixture.targets.body) as Deployment[],
    stats: structuredClone(fixture.stats.body),
    authenticated,
    failCreate: false,
    staleOnApproval: false,
    mutations: [] as Mutation[],
  };
  const response = (value: ResponseFixture) =>
    new Response(JSON.stringify(value.body), {
      status: value.status,
      headers: { 'Content-Type': 'application/json' },
    });
  const setState = (value: StateFixture) => {
    state.incident = structuredClone(value.incident.body) as Incident;
    state.targets = structuredClone(value.targets.body) as Deployment[];
    state.stats = structuredClone(value.stats.body);
  };

  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input);
      const method = init?.method ?? 'GET';
      const body = typeof init?.body === 'string' ? JSON.parse(init.body) : null;
      if (method !== 'GET')
        state.mutations.push({
          path,
          method,
          body,
          headers: Object.fromEntries(new Headers(init?.headers)),
          credentials: init?.credentials,
        });
      if (path === '/api/session') {
        if (method === 'DELETE') {
          state.authenticated = false;
          return response(session.signed_out);
        }
        return response(state.authenticated ? session.session : session.anonymous_session);
      }
      if (path === '/api/local/session' && method === 'POST') {
        state.authenticated = true;
        return response(session.signed_in);
      }
      if (path === '/api/targets') return response({ status: 200, body: state.targets });
      if (path === '/api/stats') return response({ status: 200, body: state.stats });
      if (path === '/api/incidents') {
        if (method === 'POST') {
          if (state.failCreate) throw new TypeError('Network unavailable.');
          setState(regression);
          return response(regression.submitted);
        }
        return response({ status: 200, body: state.incident ? [state.incident] : [] });
      }
      if (
        state.incident &&
        path === '/api/incidents/' + state.incident.id + '/decision' &&
        method === 'POST'
      ) {
        if (state.staleOnApproval) {
          setState(stale);
          return response(stale.decision);
        }
        const result = body.decision === 'reject' ? rejected : approved;
        setState(result);
        return response(result.decision);
      }
      if (state.incident && path === '/api/incidents/' + state.incident.id) {
        return response({ status: 200, body: state.incident });
      }
      unexpectedRequests.push(method + ' ' + path);
      throw new Error('Unrecorded characterization request: ' + method + ' ' + path);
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
  return state;
}

async function settled() {
  await waitFor(() => expect(client.isFetching()).toBe(0));
}

function text(element: Element) {
  const copy = element.cloneNode(true) as Element;
  copy.querySelectorAll('br').forEach((br) => br.replaceWith(' '));
  return copy.textContent?.replace(/\s+/g, ' ').trim() ?? '';
}

// Record user-visible structure and controls rather than React internals or CSS classes.
function observeScreen() {
  const main = screen.getByRole('main');
  const nav = screen.getByRole('navigation', { name: 'Main navigation' });
  const proposal = screen.queryByRole('heading', { name: 'Recovery proposal' })?.closest('section');
  return {
    navigation: within(nav)
      .getAllByRole('link')
      .map((link) => ({
        label: text(link),
        href: link.getAttribute('href'),
        current: link.getAttribute('aria-current'),
      })),
    headings: within(main).getAllByRole('heading').map(text),
    paragraphs: Array.from(main.querySelectorAll('p')).map(text),
    fields: ['Service', 'What went wrong?'].flatMap((label) => {
      const field = screen.queryByLabelText<HTMLInputElement | HTMLTextAreaElement>(label);
      return field
        ? [
            {
              label,
              value: field.value,
              readOnly: field.readOnly,
              required: field.required,
              minLength: field.minLength,
              maxLength: field.maxLength,
              placeholder: field.placeholder,
            },
          ]
        : [];
    }),
    buttons: screen.queryAllByRole('button').map((button) => ({
      label: button.getAttribute('aria-label') ?? text(button),
      disabled: (button as HTMLButtonElement).disabled,
    })),
    statuses: screen.queryAllByRole('status').map(text),
    alerts: screen.queryAllByRole('alert').map(text),
    proposal: proposal
      ? {
          versions: Array.from(proposal.querySelectorAll('span'))
            .map(text)
            .filter((value) => /^v\d+$/.test(value)),
          details: Array.from(proposal.querySelectorAll('dl > div')).map((row) => ({
            label: text(row.querySelector('dt')!),
            value: text(row.querySelector('dd')!),
          })),
        }
      : null,
    evidence: Array.from(main.querySelectorAll('details')).map((detail) => ({
      title: text(detail.querySelector('summary')!),
      open: detail.open,
      content: text(detail.querySelector('pre') ?? detail),
    })),
  };
}

describe('UI characterization: existing public and session screens', () => {
  it('records the signed-out overview', async () => {
    mount({ route: '/', authenticated: false });
    await screen.findByRole('button', { name: 'Sign in' });
    await settled();
    expect(observeScreen()).toMatchSnapshot();
  });
  it('records the workspace session gate', async () => {
    mount({ authenticated: false });
    await screen.findByRole('heading', { name: 'Open your workspace' });
    await settled();
    expect(observeScreen()).toMatchSnapshot();
  });
  it('records the empty workspace and disabled investigation button', async () => {
    mount();
    await screen.findByLabelText('What went wrong?');
    await settled();
    expect(observeScreen()).toMatchSnapshot();
  });
});

const states: { name: string; fixture: StateFixture; incident?: Incident }[] = [
  { name: 'queued', fixture: regression, incident: regression.submitted.body as Incident },
  { name: 'awaiting approval', fixture: regression },
  { name: 'recovering', fixture: approved, incident: approved.decision.body as Incident },
  { name: 'verified', fixture: approved },
  { name: 'rejected', fixture: rejected },
  { name: 'expired', fixture: expired },
  { name: 'stale deployment', fixture: stale },
  { name: 'healthy service', fixture: healthy },
  { name: 'dependency failure', fixture: dependency },
  { name: 'injected log instructions', fixture: injection },
];

describe('UI characterization: recorded incident states', () => {
  it.each(states)('$name', async ({ fixture, incident }) => {
    const value = incident ?? (fixture.incident.body as Incident);
    mount({ route: '/app/incidents/' + value.id, fixture, incident: value });
    await screen.findByRole('heading', { name: 'Investigation' });
    await settled();
    expect(observeScreen()).toMatchSnapshot();
  });
});

describe('UI characterization: requests and failure responses', () => {
  it('records the incident submission request and resulting proposal', async () => {
    const state = mount();
    fireEvent.change(await screen.findByLabelText('What went wrong?'), {
      target: { value: description },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Investigate incident' }));
    await screen.findByRole('button', { name: 'Approve rollback' });
    await settled();
    expect({ requests: state.mutations, screen: observeScreen() }).toMatchSnapshot();
  });

  it.each(['approve', 'reject'] as const)(
    'records the %s request and resulting screen',
    async (decision) => {
      const state = mount({
        route: '/app/incidents/' + regression.incident.body.id,
        fixture: regression,
        incident: regression.incident.body as Incident,
      });
      fireEvent.click(
        await screen.findByRole('button', {
          name: decision === 'approve' ? 'Approve rollback' : 'Reject proposal',
        }),
      );
      await waitFor(() =>
        expect(screen.queryByRole('button', { name: 'Approve rollback' })).not.toBeInTheDocument(),
      );
      await settled();
      expect({ requests: state.mutations, screen: observeScreen() }).toMatchSnapshot();
    },
  );

  it('records a stale deployment discovered during approval', async () => {
    const state = mount({
      route: '/app/incidents/' + regression.incident.body.id,
      fixture: regression,
      incident: regression.incident.body as Incident,
    });
    state.staleOnApproval = true;
    fireEvent.click(await screen.findByRole('button', { name: 'Approve rollback' }));
    await screen.findByRole('alert');
    await settled();
    expect({ requests: state.mutations, screen: observeScreen() }).toMatchSnapshot();
  });

  it('records failed submission without losing the entered description', async () => {
    const state = mount();
    state.failCreate = true;
    fireEvent.change(await screen.findByLabelText('What went wrong?'), {
      target: { value: description },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Investigate incident' }));
    await screen.findByRole('alert');
    await settled();
    expect({ requests: state.mutations, screen: observeScreen() }).toMatchSnapshot();
  });
});

it('returns an operator signing in from an incident link to that exact recovery', async () => {
  const incident = regression.incident.body as Incident;
  const state = mount({
    route: `/app/incidents/${incident.id}`,
    fixture: regression,
    incident,
    authenticated: false,
  });
  await screen.findByRole('heading', { name: 'Open your workspace' });
  fireEvent.click(
    within(screen.getByRole('main')).getByRole('button', { name: 'Sign in', exact: true }),
  );
  await screen.findByRole('button', { name: 'Approve rollback', exact: true });
  expect(screen.queryByLabelText('What went wrong?')).not.toBeInTheDocument();
  expect(state.mutations.map((request) => request.path)).toEqual(['/api/local/session']);
});

it('shows recorded deployment JSON as readable fields without exposing technical sections by default', async () => {
  const incident = structuredClone(regression.incident.body) as Incident;
  incident.evidence[0].content = JSON.stringify({
    target_id: 'checkout-dev',
    environment: 'development',
    current_version: '13',
    healthy_version: '12',
    region: 'us-east-1',
    revision: 'recorded-revision',
  });
  mount({ route: `/app/incidents/${incident.id}`, fixture: regression, incident });
  const snapshot = await screen.findByLabelText('Recorded deployment');
  expect(snapshot).toHaveTextContent('Targetcheckout-dev');
  expect(snapshot).toHaveTextContent('Revisionrecorded-revision');
  const original = screen.getByText('Deployment snapshot').closest('details')!;
  expect(original.open).toBe(false);
  fireEvent.click(within(original).getByText('Deployment snapshot'));
  expect(within(original).getByText(/"current_version":"13"/)).toBeVisible();
});
