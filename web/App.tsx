import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react';
import { NavLink, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  Check,
  CheckCheck,
  ChevronRight,
  FileCheck2,
  Fingerprint,
  GitBranch,
  History,
  LoaderCircle,
  LockKeyhole,
  LogOut,
  RotateCcw,
  ShieldCheck,
  ShieldX,
  Terminal,
  X,
} from 'lucide-react';
import { api, ApiError, post } from './api';
import { operatorApi, operatorPost, readOperatorSession, setOperatorSession } from './session';
import {
  activeStatuses,
  statusLabels,
  type AuditEvent,
  type Deployment,
  type Incident,
  type Session,
} from './types';
import s from './App.module.css';
import StatusBadge from './StatusBadge';
import { runtime } from './runtime';
import ProjectsPage from './ProjectsPage';
import type { Project } from './projects';
import { appReturnPath, beginCloudSignIn, cloudSignOut, finishCloudSignIn } from './cloudAuth';

const DashboardPage = lazy(() => import('./DashboardPage'));
const ProofPage = lazy(() => import('./ProofPage'));

const time = (value: string) =>
  new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const cx = (...classes: (string | false | undefined)[]) => classes.filter(Boolean).join(' ');
const versionLabel = (value: string) => (/^\d+$/.test(value) ? `v${value}` : value);

function Button({
  children,
  secondary = false,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { secondary?: boolean }) {
  return (
    <button {...props} className={cx(s.button, secondary && s.secondary, props.className)}>
      {children}
    </button>
  );
}
function Tag({ children }: { children: ReactNode }) {
  return <span className={s.tag}>{children}</span>;
}
function ErrorNotice({ children }: { children: ReactNode }) {
  return (
    <div role="alert" className={s.error}>
      <ShieldX size={18} aria-hidden="true" />
      <span>{children}</span>
    </div>
  );
}

export default function App() {
  const query = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const [signingIn, setSigningIn] = useState(false);
  const [authError, setAuthError] = useState('');
  const session = useQuery({
    queryKey: ['session'],
    queryFn: ({ signal }) => readOperatorSession(query, signal),
    enabled: !['/proof', '/auth/callback'].includes(location.pathname.replace(/\/$/, '')),
    refetchInterval: location.pathname.startsWith('/app')
      ? runtime.mode === 'cloud'
        ? 30_000
        : 2000
      : false,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
  });
  const pending = session.data?.access === 'pending';
  async function enter(intent: 'signin' | 'signup' | 'reauth' = 'signin') {
    if (signingIn) return;
    const returnTo = appReturnPath(`${location.pathname}${location.search}${location.hash}`);
    setSigningIn(true);
    setAuthError('');
    try {
      const current = session.data ? await readOperatorSession(query) : null;
      if (runtime.mode === 'cloud' && (!current || intent !== 'signin')) {
        await beginCloudSignIn(returnTo, intent);
        return;
      }
      setOperatorSession(query, current ?? (await post<Session>('/local/session')));
      navigate(returnTo);
    } catch {
      setAuthError('Unable to open the workspace. Please try again.');
    } finally {
      setSigningIn(false);
    }
  }
  async function leave() {
    try {
      if (runtime.mode === 'cloud') {
        setOperatorSession(query, null);
        await cloudSignOut();
        return;
      }
      await api('/session', { method: 'DELETE' });
      setOperatorSession(query, null);
      navigate('/');
    } catch {
      setAuthError('Unable to sign out. Please try again.');
    }
  }
  return (
    <>
      <a className={s.skip} href="#main">
        Skip to content
      </a>
      <header className={s.header}>
        <div className={s.headerInner}>
          <NavLink to="/" title="RevertGuard home" className={s.brand}>
            <ShieldCheck size={23} strokeWidth={1.5} aria-hidden="true" />
            RevertGuard
          </NavLink>
          <nav aria-label="Main navigation" className={s.nav}>
            {session.data && !pending ? (
              <>
                <NavLink
                  to="/app/dashboard"
                  className={({ isActive }) => (isActive ? s.activeNav : '')}
                >
                  Dashboard
                </NavLink>
                <NavLink
                  to="/app"
                  end={
                    location.pathname.startsWith('/app/projects') ||
                    location.pathname.startsWith('/app/dashboard')
                  }
                  className={({ isActive }) => (isActive ? s.activeNav : '')}
                >
                  Workspace
                </NavLink>
                <NavLink
                  to="/app/projects"
                  className={({ isActive }) => (isActive ? s.activeNav : '')}
                >
                  Projects
                </NavLink>
              </>
            ) : (
              <>
                <NavLink to="/" end className={({ isActive }) => (isActive ? s.activeNav : '')}>
                  Overview
                </NavLink>
                <NavLink to="/proof" className={({ isActive }) => (isActive ? s.activeNav : '')}>
                  Evidence
                </NavLink>
              </>
            )}
          </nav>
          <span
            className={s.demoBadge}
            title={runtime.mode === 'cloud' ? 'AWS development sandbox' : 'Local simulation'}
          >
            {runtime.mode === 'cloud' ? 'AWS sandbox' : 'Local demo'}
          </span>
          {session.data ? (
            <button className={s.operator} onClick={leave} aria-label="Sign out" title="Sign out">
              <LogOut size={18} aria-hidden="true" />
            </button>
          ) : (
            <Button onClick={() => void enter()} disabled={signingIn} className={s.headerAction}>
              {signingIn && <LoaderCircle className={s.spin} size={15} aria-hidden="true" />}Sign in
            </Button>
          )}
        </div>
      </header>
      <main id="main" className={s.main}>
        {authError && <ErrorNotice>{authError}</ErrorNotice>}
        {pending && location.pathname.startsWith('/app') ? (
          <section className={s.pendingAccess} aria-labelledby="pending-title">
            <ShieldCheck size={32} aria-hidden="true" />
            <h1 id="pending-title">Waiting for owner approval</h1>
            <p>
              Your account is signed in. Ask the RevertGuard owner to grant workspace access to your
              verified email.
            </p>
            <p>After approval, sign in again to open this page.</p>
            <div className={s.authActions}>
              <Button onClick={() => void enter('reauth')} disabled={signingIn}>
                Sign in again
              </Button>
              <Button secondary onClick={leave}>
                Sign out
              </Button>
            </div>
          </section>
        ) : (
          <Routes>
            <Route path="/auth/callback" element={<AuthCallback />} />
            <Route
              path="/"
              element={
                <Overview
                  onEnter={() => void enter()}
                  onSignup={
                    runtime.mode === 'cloud' && runtime.registration === 'open' && !session.data
                      ? () => void enter('signup')
                      : undefined
                  }
                  busy={signingIn}
                />
              }
            />
            <Route
              path="/app/dashboard"
              element={
                <Suspense fallback={<p className={s.empty}>Opening dashboard…</p>}>
                  <DashboardPage
                    session={session.data ?? undefined}
                    loading={session.isPending}
                    onEnter={enter}
                  />
                </Suspense>
              }
            />
            <Route
              path="/app"
              element={
                <Workspace
                  session={session.data ?? undefined}
                  loading={session.isPending}
                  onEnter={enter}
                />
              }
            />
            <Route
              path="/app/incidents/:id"
              element={
                <Workspace
                  session={session.data ?? undefined}
                  loading={session.isPending}
                  onEnter={enter}
                />
              }
            />
            <Route
              path="/app/projects"
              element={
                <ProjectsPage
                  session={session.data ?? undefined}
                  loading={session.isPending}
                  onEnter={enter}
                />
              }
            />
            <Route
              path="/app/projects/:projectId"
              element={
                <ProjectsPage
                  session={session.data ?? undefined}
                  loading={session.isPending}
                  onEnter={enter}
                />
              }
            />
            <Route
              path="/app/projects/:projectId/workspace"
              element={
                <Workspace
                  session={session.data ?? undefined}
                  loading={session.isPending}
                  onEnter={enter}
                />
              }
            />
            <Route
              path="/app/projects/:projectId/workspace?/incidents/:id"
              element={
                <Workspace
                  session={session.data ?? undefined}
                  loading={session.isPending}
                  onEnter={enter}
                />
              }
            />
            <Route
              path="/proof"
              element={
                <Suspense fallback={<p className={s.empty}>Opening safety evidence…</p>}>
                  <ProofPage />
                </Suspense>
              }
            />
            <Route
              path="*"
              element={
                <section className={s.empty}>
                  <h1>Page not found</h1>
                  <NavLink to="/">Return to overview</NavLink>
                </section>
              }
            />
          </Routes>
        )}
      </main>
      <footer className={s.footer}>
        <span>RevertGuard</span>
        <NavLink to="/proof">Evidence</NavLink>
        <span>{runtime.mode === 'cloud' ? 'AWS development sandbox' : 'Local simulation'}</span>
      </footer>
    </>
  );
}

function AuthCallback() {
  const query = useQueryClient();
  const navigate = useNavigate();
  const [error, setError] = useState(false);
  useEffect(() => {
    let active = true;
    void finishCloudSignIn()
      .then(async (returnTo) => ({ session: await readOperatorSession(query), returnTo }))
      .then(({ session, returnTo }) => {
        if (!active) return;
        if (!session) throw new Error('Operator session unavailable');
        setOperatorSession(query, session);
        navigate(appReturnPath(returnTo), { replace: true });
      })
      .catch(() => {
        if (active) setError(true);
      });
    return () => {
      active = false;
    };
  }, [navigate, query]);
  return (
    <section className={s.empty}>
      {error ? (
        <ErrorNotice>Unable to sign in. Return to the overview and try again.</ErrorNotice>
      ) : (
        <p>Signing in…</p>
      )}
    </section>
  );
}

function Overview({
  onEnter,
  onSignup,
  busy,
}: {
  onEnter: () => void;
  onSignup?: () => void;
  busy: boolean;
}) {
  const availability = useQuery({
    queryKey: ['registration-status'],
    queryFn: ({ signal }) =>
      api<{ status: 'closed' | 'full' | 'open' }>('/registration-status', { signal }),
    enabled: !!onSignup,
    refetchOnWindowFocus: true,
    staleTime: 15_000,
  });
  const canRegister = !!onSignup && availability.data?.status === 'open';
  return (
    <section className={s.hero}>
      <div>
        <h1>
          A safer way
          <br />
          back to healthy.
        </h1>
        <p>Investigate deployment failures, review the evidence, and approve a recovery.</p>
        <div className={s.authActions}>
          <Button onClick={onEnter} disabled={busy}>
            Open dashboard
            <ChevronRight size={17} aria-hidden="true" />
          </Button>
          {canRegister && (
            <Button secondary onClick={onSignup} disabled={busy}>
              Create account
            </Button>
          )}
        </div>
        {canRegister && (
          <p className={s.signupNote}>
            Registration is open to five new users. Workspace access requires owner approval.
          </p>
        )}
        {onSignup && availability.data?.status === 'full' && (
          <p className={s.signupNote} role="status">
            Registration is full. Existing users can still sign in.
          </p>
        )}
        {onSignup && availability.isError && (
          <p className={s.signupNote} role="status">
            Registration availability could not be checked.{' '}
            <button type="button" onClick={() => void availability.refetch()}>
              Try again
            </button>
          </p>
        )}
      </div>
      <div className={s.workflow}>
        <h2>From incident to recovery</h2>
        <ol>
          <li>
            <Terminal size={21} aria-hidden="true" />
            <div>
              <h3>Investigate</h3>
              <p>Review the deployment and recent errors.</p>
            </div>
          </li>
          <li>
            <Fingerprint size={21} aria-hidden="true" />
            <div>
              <h3>Approve</h3>
              <p>Review and approve the proposed change.</p>
            </div>
          </li>
          <li>
            <CheckCheck size={21} aria-hidden="true" />
            <div>
              <h3>Verify</h3>
              <p>Confirm the service is healthy again.</p>
            </div>
          </li>
        </ol>
      </div>
    </section>
  );
}

function Workspace({
  session,
  loading,
  onEnter,
}: {
  session: Session | undefined;
  loading: boolean;
  onEnter: () => void;
}) {
  const { id, projectId } = useParams();
  const location = useLocation();
  const apiPrefix = projectId ? `/projects/${projectId}/recovery` : '';
  const workspacePath = projectId ? `/app/projects/${projectId}/workspace` : '/app';
  const scopedKey = (name: string, itemId?: string) => [
    name,
    ...(itemId ? [itemId] : []),
    ...(projectId ? [projectId] : []),
  ];
  const navigate = useNavigate();
  const query = useQueryClient();
  const [description, setDescription] = useState(() =>
    typeof location.state?.description === 'string'
      ? location.state.description.slice(0, 2000)
      : '',
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const pendingInvestigation = useRef<{
    owner: string;
    endpoint: string;
    description: string;
    key: string;
  } | null>(null);
  const investigationInFlight = useRef(false);
  const connection = useQuery({
    queryKey: ['workspace-connection', session?.owner, projectId],
    queryFn: ({ signal }) => operatorApi<Project>(query, `/projects/${projectId}`, { signal }),
    enabled: !!session && !!projectId,
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
  });
  const available =
    !projectId ||
    (!!connection.data?.healthy_release_id &&
      ['active', 'simulation'].includes(connection.data.status));
  const incidents = useQuery({
    queryKey: scopedKey('incidents'),
    queryFn: ({ signal }) => operatorApi<Incident[]>(query, `${apiPrefix}/incidents`, { signal }),
    enabled: !!session && available,
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
  });
  const selected = useQuery({
    queryKey: scopedKey('incident', id),
    queryFn: ({ signal }) =>
      operatorApi<Incident>(query, `${apiPrefix}/incidents/${id}`, { signal }),
    enabled: !!session && !!id,
    refetchInterval: (q) =>
      available &&
      q.state.data &&
      (activeStatuses.has(q.state.data.status) || q.state.data.status === 'awaiting_approval')
        ? runtime.mode === 'local'
          ? 700
          : 3000
        : false,
  });
  const deployment = useQuery({
    queryKey: scopedKey('targets'),
    queryFn: ({ signal }) => operatorApi<Deployment[]>(query, `${apiPrefix}/targets`, { signal }),
    enabled: !!session && available,
    staleTime: 30000,
    refetchInterval: false,
  });
  const stats = useQuery({
    queryKey: scopedKey('stats'),
    queryFn: ({ signal }) =>
      operatorApi<{ pending_approvals: number; verified_recoveries: number }>(
        query,
        `${apiPrefix}/stats`,
        {
          signal,
        },
      ),
    enabled: !!session && available,
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
  });
  const current = selected.data;
  const pendingReview = !id
    ? incidents.data?.find(
        (item) =>
          item.status === 'awaiting_approval' &&
          !!item.proposal &&
          item.proposal.expires_at > Date.now() / 1000,
      )
    : undefined;
  useEffect(() => {
    if (!current) return;
    void query.invalidateQueries({ queryKey: scopedKey('targets') });
    void query.invalidateQueries({ queryKey: scopedKey('stats') });
    void query.invalidateQueries({ queryKey: scopedKey('incidents') });
  }, [id, current?.status, query]);
  async function investigate(event: React.FormEvent) {
    event.preventDefault();
    if (!session || investigationInFlight.current) return;
    investigationInFlight.current = true;
    setBusy(true);
    setError('');
    const endpoint = `${apiPrefix}/incidents`;
    const request = { target_id: projectId ?? 'checkout-dev', description };
    try {
      let headers: Record<string, string> | undefined;
      if (runtime.mode === 'cloud') {
        const previous = pendingInvestigation.current;
        const key =
          previous?.owner === session.owner &&
          previous.endpoint === endpoint &&
          previous.description === description
            ? previous.key
            : crypto.randomUUID();
        pendingInvestigation.current = { owner: session.owner, endpoint, description, key };
        headers = { 'Idempotency-Key': key };
      }
      const result = await operatorPost<Incident>(query, endpoint, request, headers);
      pendingInvestigation.current = null;
      query.setQueryData(scopedKey('incident', result.id), result);
      navigate(`${workspacePath}/incidents/${result.id}`);
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 401)) {
        setError(err instanceof Error ? err.message : 'Unable to investigate. Please try again.');
      }
    } finally {
      investigationInFlight.current = false;
      setBusy(false);
    }
  }
  if (loading) return <Loading />;
  if (!session)
    return (
      <section className={s.login}>
        <LockKeyhole size={30} strokeWidth={1.5} aria-hidden="true" />
        <h1>Open your workspace</h1>
        <p>Investigate an incident and review a recovery.</p>
        <Button onClick={onEnter}>Sign in</Button>
      </section>
    );
  if (projectId && connection.isPending) return <Loading />;
  if (projectId && connection.isError) return <ErrorNotice>{connection.error.message}</ErrorNotice>;
  if (!available)
    return (
      <>
        <NavLink to={`/app/projects/${projectId}`}>Manage project connection</NavLink>
        <h1>{id ? 'Recorded incident' : 'Project connection inactive'}</h1>
        <p>
          {connection.data?.status === 'paused'
            ? 'This project is paused.'
            : 'This connection requires setup.'}{' '}
          Recovery actions are unavailable.
        </p>
        {id && selected.isPending && <Loading />}
        {selected.isError && <ErrorNotice>{selected.error.message}</ErrorNotice>}
        {current && (
          <>
            <Investigation incident={current} />
            <section className={s.card}>
              <h2>Activity</h2>
              <Timeline incident={current} />
            </section>
          </>
        )}
        <NavLink to="/app/dashboard">All history</NavLink>
      </>
    );
  const target = deployment.data?.[0];
  return (
    <>
      {projectId && <NavLink to={`/app/projects/${projectId}`}>Manage project connection</NavLink>}
      <section className={s.workspaceHeading}>
        <div>
          <h1>Incident recovery</h1>
          <p>Investigate a failure and review the proposed change.</p>
        </div>
        {id ? (
          <Button secondary onClick={() => navigate(workspacePath)}>
            New investigation
          </Button>
        ) : (
          <Tag>{target?.environment === 'staging' ? 'Staging' : 'Development'}</Tag>
        )}
      </section>
      <div className={s.stats}>
        <div>
          <span>Service health</span>
          <strong>
            <Activity size={17} aria-hidden="true" />
            {!target
              ? 'Loading…'
              : target.health === 'unknown'
                ? 'Unknown'
                : target.health === 'healthy'
                  ? 'Healthy'
                  : target.health === 'dependency_failure'
                    ? 'Dependency issue'
                    : 'Degraded'}
          </strong>
        </div>
        <div>
          <span>Awaiting approval</span>
          <strong>{stats.data?.pending_approvals ?? '—'}</strong>
        </div>
        <div>
          <span>Recoveries</span>
          <strong>{stats.data?.verified_recoveries ?? '—'}</strong>
        </div>
      </div>
      {deployment.isError && (
        <ErrorNotice>Unable to load the service. Please refresh the page.</ErrorNotice>
      )}
      <div className={cx(s.workGrid, !!id && s.selectedGrid)}>
        <div className={s.investigationColumn}>
          {!id && (
            <section className={s.card} aria-labelledby="incident-form-title">
              <div className={s.cardHeading}>
                <h2 id="incident-form-title">Investigate an incident</h2>
                <Terminal size={19} aria-hidden="true" />
              </div>
              <form onSubmit={investigate} className={s.form}>
                <label htmlFor="service">Service</label>
                <div className={s.targetField}>
                  <GitBranch size={17} aria-hidden="true" />
                  <input
                    id="service"
                    readOnly
                    value={
                      projectId
                        ? `${target?.name ?? projectId} · ${target?.environment ?? 'Development'}`
                        : 'Checkout API · Development'
                    }
                  />
                  <LockKeyhole size={15} aria-hidden="true" />
                </div>
                <label htmlFor="description">What went wrong?</label>
                <textarea
                  id="description"
                  rows={4}
                  minLength={5}
                  maxLength={2000}
                  required
                  placeholder="Describe the failure and when it started."
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                />
                <Button
                  disabled={
                    busy ||
                    description.trim().length < 5 ||
                    (!!current && activeStatuses.has(current.status))
                  }
                >
                  {busy ? (
                    <LoaderCircle size={16} className={s.spin} aria-hidden="true" />
                  ) : (
                    <Activity size={16} aria-hidden="true" />
                  )}
                  Investigate incident
                </Button>
                {error && <ErrorNotice>{error}</ErrorNotice>}
              </form>
            </section>
          )}
          {selected.isError && <ErrorNotice>{selected.error.message}</ErrorNotice>}
          {current && <Investigation incident={current} />}
        </div>
        <aside className={s.recoveryColumn} aria-label="Recovery controls">
          <Approval
            key={`${projectId ?? 'checkout-dev'}-${current?.id ?? 'empty'}`}
            incident={current}
            apiPrefix={apiPrefix}
            projectId={projectId}
            environment={target?.environment}
            onReview={
              pendingReview
                ? () => navigate(`${workspacePath}/incidents/${pendingReview.id}`)
                : undefined
            }
          />
          <section className={cx(s.card, s.compactCard)}>
            <div className={s.cardHeading}>
              <h2>Deployment</h2>
              <GitBranch size={17} aria-hidden="true" />
            </div>
            <dl className={s.definitionList}>
              <div>
                <dt>Environment</dt>
                <dd>{target?.environment === 'staging' ? 'Staging' : 'Development'}</dd>
              </div>
              <div>
                <dt>Current version</dt>
                <dd className={s.mono}>{target ? versionLabel(target.current_version) : '—'}</dd>
              </div>
              <div>
                <dt>Healthy version</dt>
                <dd className={s.mono}>{target ? versionLabel(target.healthy_version) : '—'}</dd>
              </div>
            </dl>
          </section>
        </aside>
        {current && (
          <section className={s.card} aria-labelledby="activity-title">
            <div className={s.cardHeading}>
              <h2 id="activity-title">Activity</h2>
              <History size={18} aria-hidden="true" />
            </div>
            <Timeline incident={current} />
          </section>
        )}
        <section className={cx(s.card, s.historyCard)}>
          <div className={s.cardHeading}>
            <h2>Recent incidents</h2>
            <NavLink to="/app/dashboard">All history</NavLink>
          </div>
          {incidents.isError ? (
            <ErrorNotice>Unable to load recent incidents.</ErrorNotice>
          ) : incidents.data?.length ? (
            <div className={s.history}>
              {incidents.data.slice(0, 6).map((item) => (
                <NavLink
                  key={item.id}
                  to={`${workspacePath}/incidents/${item.id}`}
                  className={cx(s.historyItem, id === item.id && s.historyActive)}
                >
                  <div>
                    <span>{item.description}</span>
                    <small>
                      <StatusBadge value={item.status} /> · {time(item.created_at)}
                    </small>
                  </div>
                  <ChevronRight size={16} aria-hidden="true" />
                </NavLink>
              ))}
            </div>
          ) : (
            <p className={s.muted}>Your investigations will appear here.</p>
          )}
        </section>
      </div>
    </>
  );
}

function Investigation({ incident }: { incident: Incident }) {
  const running = activeStatuses.has(incident.status);
  return (
    <section className={s.card} aria-labelledby="investigation-title">
      <div className={s.cardHeading}>
        <h2 id="investigation-title">Investigation</h2>
        <span role="status">
          {running && <LoaderCircle size={13} className={s.spin} aria-hidden="true" />}
          <StatusBadge value={incident.status} />
        </span>
      </div>
      {incident.execution?.verified ? (
        <div className={s.verified}>
          <CheckCheck size={23} aria-hidden="true" />
          <div>
            <strong>Healthy state restored.</strong>
            <p>
              {versionLabel(incident.execution.from_version)} to{' '}
              {versionLabel(incident.execution.to_version)} · {incident.execution.checks_passed}{' '}
              checks passed
            </p>
          </div>
        </div>
      ) : incident.summary !== incident.block_reason ? (
        <p className={s.diagnosis}>
          {incident.status === 'failed'
            ? 'Unable to complete this investigation. Start a new investigation to try again.'
            : incident.summary}
        </p>
      ) : null}
      {incident.block_reason && (
        <div className={s.blocked}>
          <ShieldX size={19} aria-hidden="true" />
          <div>
            <strong>Change prevented</strong>
            <p>{incident.block_reason}</p>
          </div>
        </div>
      )}
      {incident.evidence.some((item) => item.quarantined) && (
        <p className={s.muted}>
          Unsafe evidence was quarantined and excluded from the recommendation.
        </p>
      )}
      <DeploymentEvidence incident={incident} />
      {!!incident.evidence.length && (
        <div className={s.evidence}>
          {incident.evidence.map((item) => (
            <details key={item.id}>
              <summary>
                <span>
                  <FileCheck2 size={16} aria-hidden="true" />
                  {item.title}
                </span>
              </summary>
              <span className={s.source}>
                {item.id === 'errors'
                  ? 'Last 15 minutes'
                  : item.id === 'runbook'
                    ? item.source
                    : item.quarantined
                      ? 'Excluded from the recovery recommendation'
                      : 'Version and environment'}
              </span>
              <pre className={item.id === 'errors' ? s.logText : s.recordedText}>
                {item.content}
              </pre>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}

function DeploymentEvidence({ incident }: { incident: Incident }) {
  const item = incident.evidence.find((entry) => entry.id === 'deployment' && !entry.quarantined);
  if (!item) return null;
  let fields: Record<string, unknown>;
  try {
    fields = JSON.parse(item.content);
  } catch {
    return null;
  }
  if (!fields || typeof fields !== 'object' || Array.isArray(fields)) return null;
  const labels: Record<string, string> = {
    name: 'Service',
    target_id: 'Target',
    environment: 'Environment',
    current_version: 'Recorded version',
    healthy_version: 'Healthy version',
    region: 'Region',
    revision: 'Revision',
  };
  return (
    <dl className={s.snapshot} aria-label="Recorded deployment">
      {Object.entries(labels).map(([key, label]) =>
        typeof fields[key] === 'string' ? (
          <div key={key}>
            <dt>{label}</dt>
            <dd>{String(fields[key])}</dd>
          </div>
        ) : null,
      )}
    </dl>
  );
}

function Approval({
  incident,
  apiPrefix = '',
  projectId,
  onReview,
  environment = 'development',
}: {
  incident: Incident | undefined;
  apiPrefix?: string;
  projectId?: string;
  onReview?: () => void;
  environment?: string;
}) {
  const query = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (incident?.status !== 'awaiting_approval' || !incident.proposal) return;
    const expiry = incident.proposal.expires_at * 1000;
    setNow(Date.now());
    if (expiry <= Date.now()) return;
    const timer = setInterval(() => {
      const next = Date.now();
      setNow(next);
      if (next >= expiry) clearInterval(timer);
    }, 1000);
    return () => clearInterval(timer);
  }, [incident?.status, incident?.proposal?.expires_at]);
  async function decide(decision: 'approve' | 'reject') {
    if (!incident?.proposal || incident.approval_gate) return;
    setBusy(true);
    setError('');
    try {
      await operatorPost(
        query,
        `${apiPrefix}/incidents/${incident.id}/decision`,
        { decision, action_hash: incident.proposal.action_hash },
        { 'Idempotency-Key': crypto.randomUUID() },
      );
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 401)) {
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to record your decision. Please try again.',
        );
      }
    } finally {
      setBusy(false);
      await query.invalidateQueries({
        queryKey: ['incident', incident.id, ...(projectId ? [projectId] : [])],
      });
      void query.invalidateQueries({ queryKey: ['targets'] });
    }
  }
  const proposal = incident?.proposal;
  const seconds = proposal ? Math.max(0, Math.ceil(proposal.expires_at - now / 1000)) : 0;
  const awaiting = incident?.status === 'awaiting_approval';
  const investigating = !!incident && activeStatuses.has(incident.status);
  return (
    <section className={cx(s.card, s.approvalCard)} aria-labelledby="approval-title">
      <div className={s.cardHeading}>
        <h2 id="approval-title">Recovery proposal</h2>
        <LockKeyhole size={18} aria-hidden="true" />
      </div>
      {proposal ? (
        <>
          <StatusBadge value={incident!.status} />
          <div className={s.approvalVersions}>
            <span className={cx(s.mono, proposal.expected_version.length > 16 && s.longVersion)}>
              {versionLabel(proposal.expected_version)}
            </span>
            <RotateCcw size={24} aria-hidden="true" />
            <span className={cx(s.mono, proposal.target_version.length > 16 && s.longVersion)}>
              {versionLabel(proposal.target_version)}
            </span>
          </div>
          <p className={s.approvalDescription}>
            {incident?.status === 'verified' ? 'Restored' : 'Restore'} the approved healthy version
            of{' '}
            <strong>
              {proposal.function_name}:{proposal.alias}
            </strong>
            .
          </p>
          <dl className={s.definitionList}>
            <div>
              <dt>Environment</dt>
              <dd>{environment === 'staging' ? 'Staging' : 'Development'}</dd>
            </div>
            <div>
              <dt>Region</dt>
              <dd className={s.mono}>{proposal.region}</dd>
            </div>
            <div>
              <dt>Revision</dt>
              <dd className={s.mono} title={proposal.expected_revision}>
                {proposal.expected_revision.slice(0, 8)}
              </dd>
            </div>
            {awaiting && (
              <div>
                <dt>Approval expires in</dt>
                <dd className={s.mono}>
                  {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}
                </dd>
              </div>
            )}
          </dl>
          {awaiting && incident?.approval_gate && (
            <ErrorNotice>
              {incident.approval_gate === 'paused'
                ? 'The owner has paused recovery. This proposal remains available for review.'
                : 'The current AWS deployment could not be verified. You can review the recorded proposal while verification is unavailable.'}
            </ErrorNotice>
          )}
          {awaiting && (
            <div className={s.approvalButtons}>
              <Button
                onClick={() => decide('approve')}
                disabled={seconds === 0 || busy || !!incident?.approval_gate}
              >
                {busy ? (
                  <LoaderCircle size={16} className={s.spin} aria-hidden="true" />
                ) : (
                  <ShieldCheck size={16} aria-hidden="true" />
                )}
                Approve rollback
              </Button>
              <Button
                secondary
                onClick={() => decide('reject')}
                disabled={seconds === 0 || busy || !!incident?.approval_gate}
              >
                <X size={15} aria-hidden="true" />
                Reject proposal
              </Button>
            </div>
          )}
          {error && <ErrorNotice>{error}</ErrorNotice>}
        </>
      ) : (
        <div className={s.awaiting}>
          <h3>
            {onReview
              ? 'Recovery needs approval'
              : investigating
                ? 'Investigation in progress'
                : 'No recovery proposed'}
          </h3>
          <p>
            {onReview
              ? 'An investigation is ready. Review the proposed change before approving.'
              : !incident
                ? 'Investigate an incident to review a recovery proposal.'
                : investigating
                  ? 'Reviewing the evidence before proposing a change.'
                  : incident.status === 'needs_review'
                    ? 'Review the investigation before making a change.'
                    : incident.status === 'blocked' || incident.status === 'failed'
                      ? 'Review the investigation details before trying again.'
                      : 'No rollback is recommended for this incident.'}
          </p>
          {onReview && (
            <Button onClick={onReview}>
              Review proposal
              <ChevronRight size={16} aria-hidden="true" />
            </Button>
          )}
        </div>
      )}
    </section>
  );
}

function activityTitle(event: AuditEvent) {
  const titles: Record<string, string> = {
    queued: 'Investigation started',
    deployment: 'Deployment reviewed',
    logs: 'Error logs reviewed',
    runbook: 'Recovery procedure reviewed',
    approval: 'Recovery ready for review',
    execution: 'Recovery started',
  };
  if (event.stage === 'decision')
    return event.title.includes('rejected') ? 'Recovery rejected' : 'Recovery approved';
  if (event.stage === 'policy')
    return event.title.includes('Quarantined')
      ? 'Unsafe log instructions ignored'
      : 'Change prevented';
  if (event.stage === 'error') return 'Review required';
  return titles[event.stage] ?? event.title;
}
function Timeline({ incident }: { incident: Incident }) {
  return (
    <ol className={s.timeline}>
      {incident.events.map((event) => (
        <li key={event.id}>
          <span className={s.timelineIcon}>
            <Check size={13} aria-hidden="true" />
          </span>
          <span>{activityTitle(event)}</span>
          <time dateTime={event.at} title={new Date(event.at).toLocaleString()}>
            {time(event.at)}
          </time>
        </li>
      ))}
    </ol>
  );
}
function Loading() {
  return (
    <div className={s.loading} role="status">
      <LoaderCircle size={19} className={s.spin} aria-hidden="true" />
      Loading workspace…
    </div>
  );
}
