import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  CheckCheck,
  Clock3,
  FolderGit2,
  LockKeyhole,
  RefreshCw,
  Search,
  ShieldCheck,
  Terminal,
} from 'lucide-react';
import { ApiError } from './api';
import { operatorApi, operatorBlob, operatorPost } from './session';
import { statusLabels, type Session, type Status } from './types';
import type { components } from './generated/schema';
import s from './Dashboard.module.css';

type Snapshot = components['schemas']['DashboardSnapshot'];
type Incident = components['schemas']['DashboardIncident'];
type IncidentPage = components['schemas']['DashboardIncidentPage'];
type Project = components['schemas']['DashboardProject'];
type Window = '24h' | '7d' | '30d';
type Filters = { range: Window; project: string; status: string; q: string };

function age(value: string | null | undefined, now: number) {
  if (!value) return 'No recorded check';
  const minutes = Math.max(0, Math.floor((now - Date.parse(value)) / 60000));
  return minutes === 0
    ? 'Checked just now'
    : minutes < 60
      ? `Checked ${minutes}m ago`
      : `Checked ${Math.floor(minutes / 60)}h ago`;
}
function duration(value: number | null | undefined) {
  return value == null
    ? 'Unavailable'
    : value < 60
      ? `${Math.round(value)}s`
      : `${Math.round(value / 60)}m`;
}
function status(value: string) {
  return statusLabels[value as Status] ?? value.replaceAll('_', ' ');
}
const version = (value: string) => (/^\d+$/.test(value) ? `v${value}` : value);
const origin = (value: string | undefined) =>
  ({
    manual: 'Manual request',
    automatic: 'Automatic signal',
    simulated_event: 'Simulated signal',
    unknown: 'Source unavailable',
  })[value ?? 'unknown'];

export default function DashboardPage({
  session,
  loading,
  onEnter,
}: {
  session: Session | undefined;
  loading: boolean;
  onEnter: () => void;
}) {
  const query = useQueryClient();
  const [filters, setFilters] = useState<Filters>({ range: '7d', project: '', status: '', q: '' });
  const [search, setSearch] = useState('');
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [checking, setChecking] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [now, setNow] = useState(Date.now());
  const [projectOptions, setProjectOptions] = useState<Project[]>([]);
  useEffect(() => {
    const id = window.setInterval(() => {
      if (!document.hidden) setNow(Date.now());
    }, 1000);
    return () => window.clearInterval(id);
  }, []);
  const base = new URLSearchParams({ range: filters.range });
  if (filters.project) base.set('project_id', filters.project);
  const dashboard = useQuery({
    queryKey: ['dashboard', session?.owner, filters.range, filters.project],
    queryFn: ({ signal }) => operatorApi<Snapshot>(query, `/dashboard?${base}`, { signal }),
    enabled: !!session,
    staleTime: 15000,
    refetchInterval: 30000,
    refetchIntervalInBackground: false,
  });
  const historyParams = new URLSearchParams(base);
  if (filters.status) historyParams.set('status', filters.status);
  if (filters.q) historyParams.set('q', filters.q);
  const cursor = cursors[cursors.length - 1];
  if (cursor) historyParams.set('cursor', cursor);
  const history = useQuery({
    queryKey: ['dashboard-history', session?.owner, filters, cursor],
    queryFn: ({ signal }) =>
      operatorApi<IncidentPage>(query, `/dashboard/incidents?${historyParams}`, { signal }),
    enabled: !!session,
    staleTime: 15000,
  });
  useEffect(() => {
    if (dashboard.data && !filters.project) setProjectOptions(dashboard.data.projects);
  }, [dashboard.data, filters.project]);
  function filter(change: Partial<Filters>) {
    setFilters((current) => ({ ...current, ...change }));
    setCursors([undefined]);
  }
  function searchHistory(event: FormEvent) {
    event.preventDefault();
    filter({ q: search.trim() });
  }
  async function checkHealth(project: Project) {
    setChecking(project.id);
    setError('');
    setNotice('');
    try {
      await operatorPost(query, '/dashboard/health-refresh', { project_id: project.id });
      await query.invalidateQueries({ queryKey: ['dashboard'] });
      setNotice(`${project.name}: health checks recorded.`);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'Unable to check health. Try again.');
    } finally {
      setChecking(null);
    }
  }
  async function download(format: 'json' | 'csv') {
    setDownloading(true);
    setError('');
    try {
      const params = new URLSearchParams(base);
      params.set('format', format);
      const blob = await operatorBlob(query, `/dashboard/report?${params}`);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `revertguard-report.${format}`;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice(
        `Downloaded the ${format.toUpperCase()} report. Free text, logs and approval data are excluded.`,
      );
    } catch {
      setError('Unable to download the report. Try again.');
    } finally {
      setDownloading(false);
    }
  }
  if (loading)
    return (
      <section className={s.empty} aria-busy="true">
        Opening your dashboard…
      </section>
    );
  if (!session)
    return (
      <section className={s.empty}>
        <LockKeyhole size={30} aria-hidden="true" />
        <h1>Open your dashboard</h1>
        <p>Sign in to review your services, approvals and recovery history.</p>
        <button className={s.primary} onClick={onEnter}>
          Open workspace <ArrowRight size={16} aria-hidden="true" />
        </button>
      </section>
    );
  const data = dashboard.data;
  return (
    <div className={s.page}>
      <header className={s.heading}>
        <div>
          <p className={s.eyebrow}>
            Operations / {session.mode === 'local' ? 'Local simulation' : 'AWS development'}
          </p>
          <h1>Recovery dashboard</h1>
          <p>The state of your services. The changes that need you.</p>
        </div>
        <div className={s.headingActions}>
          <Link className={s.secondary} to="/proof">
            Safety evidence <ArrowUpRight size={15} aria-hidden="true" />
          </Link>
          <Link className={s.primary} to="/app">
            Investigate incident <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </header>
      <div className={s.toolbar}>
        <div className={s.filters}>
          <label>
            Period
            <select
              value={filters.range}
              onChange={(e) => filter({ range: e.target.value as Window })}
            >
              <option value="24h">Last 24 hours</option>
              <option value="7d">Last 7 days</option>
              <option value="30d">Last 30 days</option>
            </select>
          </label>
          <label>
            Project
            <select value={filters.project} onChange={(e) => filter({ project: e.target.value })}>
              <option value="">All projects</option>
              {projectOptions.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className={s.exportActions}>
          <button
            className={s.textButton}
            disabled={!data || downloading}
            onClick={() => download('csv')}
          >
            <ArrowDownToLine size={15} aria-hidden="true" /> CSV
          </button>
          <button
            className={s.textButton}
            disabled={!data || downloading}
            onClick={() => download('json')}
          >
            JSON
          </button>
          <button
            className={s.iconButton}
            aria-label="Refresh recorded dashboard"
            disabled={dashboard.isFetching}
            onClick={() => {
              void dashboard.refetch();
              void history.refetch();
            }}
          >
            <RefreshCw size={16} aria-hidden="true" />
          </button>
        </div>
      </div>
      {(error || dashboard.isError) && (
        <p role="alert" className={s.error}>
          {error || 'Unable to load recorded service data. Refresh to try again.'}
        </p>
      )}
      {notice && (
        <p role="status" className={s.notice}>
          {notice}
        </p>
      )}
      {dashboard.isPending && (
        <p className={s.loading} role="status">
          Reading your recorded service data…
        </p>
      )}
      {data && (
        <>
          <div className={s.stats} aria-label="Recovery metrics">
            <Metric
              label="Investigations"
              value={data.metrics.investigations}
              detail="In the selected period"
            />
            <Metric
              label="Awaiting approval"
              value={data.metrics.awaiting_approval}
              detail="Open a proposal to review"
            />
            <Metric
              label="Verified recoveries"
              value={data.metrics.verified}
              detail="Required checks passed"
            />
            <Metric
              label="Changes prevented"
              value={data.metrics.blocked}
              detail="Kept separate from failures"
            />
          </div>
          {data.coverage.truncated && (
            <p role="status" className={s.notice}>
              This view is limited to the latest {data.coverage.limit} indexed records. Counts cover
              the displayed history; older records may be omitted.
            </p>
          )}
          <div className={s.twoColumns}>
            <section className={s.card} aria-labelledby="attention-title">
              <div className={s.cardHeading}>
                <h2 id="attention-title">Needs your attention</h2>
                <Clock3 size={19} aria-hidden="true" />
              </div>
              {(data.actions ?? []).length === 0 ? (
                <div className={s.calm}>
                  <ShieldCheck size={26} aria-hidden="true" />
                  <h3>Nothing waiting on you</h3>
                  <p>New approvals and investigations needing review appear here.</p>
                </div>
              ) : (
                <ul className={s.actionList}>
                  {data.actions.map((row) => (
                    <li key={`${row.project_id}:${row.id}`}>
                      <div>
                        <span className={s.badge}>{status(row.status)}</span>
                        <h3>{row.project_name}</h3>
                        <p>
                          {row.uncertain
                            ? 'A change may have completed. Open the recorded outcome for read-only reconciliation.'
                            : row.status === 'expired'
                              ? 'The approval window ended. A new investigation creates a fresh proposal.'
                              : row.summary || row.description}
                        </p>
                        {row.status === 'awaiting_approval' && row.expires_at && (
                          <span className={s.countdown}>
                            {now < row.expires_at * 1000
                              ? `${Math.max(0, Math.ceil((row.expires_at * 1000 - now) / 1000))}s left to review`
                              : 'Approval window ended. Refresh the record.'}
                          </span>
                        )}
                      </div>
                      <Link className={s.actionLink} to={row.href}>
                        {row.status === 'awaiting_approval' ? 'Review proposal' : 'Review incident'}
                        <ArrowRight size={16} aria-hidden="true" />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className={`${s.card} ${s.usageCard}`} aria-labelledby="usage-title">
              <div className={s.cardHeading}>
                <h2 id="usage-title">Investigation allowance</h2>
                <Terminal size={19} aria-hidden="true" />
              </div>
              <div className={s.allowance}>
                <strong>{data.budget.remaining ?? '—'}</strong>
                <span>remaining{data.budget.limit != null && ` of ${data.budget.limit}`}</span>
              </div>
              <p>
                {data.budget.used ?? 'Unknown'} used · {data.budget.scope}
              </p>
              {data.budget.limit != null && data.budget.used != null && (
                <meter
                  aria-label="Investigations used"
                  min={0}
                  max={data.budget.limit}
                  value={data.budget.used}
                >
                  {data.budget.used} of {data.budget.limit}
                </meter>
              )}
              <dl className={s.smallMetrics}>
                <div>
                  <dt>Reported input tokens</dt>
                  <dd>{data.metrics.input_tokens?.toLocaleString() ?? 'Unavailable'}</dd>
                </div>
                <div>
                  <dt>Reported output tokens</dt>
                  <dd>{data.metrics.output_tokens?.toLocaleString() ?? 'Unavailable'}</dd>
                </div>
              </dl>
              <p className={s.caption}>
                {session.mode === 'local'
                  ? 'Deterministic simulation. No models or AWS accounts are called.'
                  : `Usage is available for ${data.metrics.usage_records} recorded investigations. These are reported harness tokens, not a complete AWS bill.`}
              </p>
            </section>
          </div>
          <section className={s.section} aria-labelledby="services-title">
            <div className={s.sectionHeading}>
              <div>
                <h2 id="services-title">Your services</h2>
                <p>Recorded health with the time it was observed.</p>
              </div>
              <Link to="/app/projects" className={s.actionLink}>
                Manage projects <ArrowUpRight size={16} aria-hidden="true" />
              </Link>
            </div>
            <div className={s.projectGrid}>
              {data.projects.map((project) => (
                <ProjectCard
                  key={project.id}
                  project={project}
                  now={now}
                  checking={checking === project.id}
                  onCheck={() => checkHealth(project)}
                />
              ))}
            </div>
          </section>
          <div className={s.trendGrid}>
            <section className={s.card} aria-labelledby="trend-title">
              <div className={s.cardHeading}>
                <div>
                  <h2 id="trend-title">Investigation activity</h2>
                  <p className={s.caption}>By incident creation date · UTC</p>
                </div>
                <Activity size={19} aria-hidden="true" />
              </div>
              <Trend days={data.trend} />
            </section>
            <section className={s.card} aria-labelledby="timing-title">
              <div className={s.cardHeading}>
                <h2 id="timing-title">Measured outcomes</h2>
                <CheckCheck size={19} aria-hidden="true" />
              </div>
              <dl className={s.measurements}>
                <div>
                  <dt>Median recovery time</dt>
                  <dd>{duration(data.metrics.recovery_seconds)}</dd>
                </div>
                <div>
                  <dt>Median approval wait</dt>
                  <dd>{duration(data.metrics.approval_wait_seconds)}</dd>
                </div>
                <div>
                  <dt>Needs review</dt>
                  <dd>{data.metrics.needs_review}</dd>
                </div>
                <div>
                  <dt>Failed investigations</dt>
                  <dd>{data.metrics.failed}</dd>
                </div>
              </dl>
              <p className={s.caption}>
                Recovery time runs from incident creation to recorded verification. It is not a
                measurement of the full outage. Missing history stays unavailable.
              </p>
            </section>
          </div>
          <section className={s.section} aria-labelledby="history-title">
            <div className={s.sectionHeading}>
              <div>
                <h2 id="history-title">Incident history</h2>
                <p>Review the evidence and outcome for each investigation.</p>
              </div>
              <span className={s.caption}>
                Updated{' '}
                {new Date(data.as_of).toLocaleTimeString([], {
                  hour: '2-digit',
                  minute: '2-digit',
                })}
              </span>
            </div>
            <div className={s.historyFilters}>
              <form onSubmit={searchHistory} role="search">
                <label className={s.searchField}>
                  <Search size={16} aria-hidden="true" />
                  <span className={s.srOnly}>Search incidents</span>
                  <input
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    maxLength={200}
                    placeholder="Search incidents…"
                  />
                </label>
                <button className={s.secondary} type="submit">
                  Search
                </button>
              </form>
              <label className={s.statusFilter}>
                Status
                <select
                  aria-label="Status"
                  value={filters.status}
                  onChange={(e) => filter({ status: e.target.value })}
                >
                  <option value="">All outcomes</option>
                  {Object.entries(statusLabels).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {history.isError ? (
              <p role="alert" className={s.error}>
                Unable to load incident history. Refresh the list to try again.
              </p>
            ) : history.isPending ? (
              <p role="status" className={s.loading}>
                Reading incident history…
              </p>
            ) : history.data.items.length === 0 ? (
              <div className={s.historyEmpty}>
                <FolderGit2 size={24} aria-hidden="true" />
                <h3>No incidents in this view</h3>
                <p>Change the filters or start an investigation from Workspace.</p>
                <Link to="/app" className={s.actionLink}>
                  Open workspace <ArrowRight size={16} aria-hidden="true" />
                </Link>
              </div>
            ) : (
              <div className={s.incidentList}>
                {history.data.items.map((row) => (
                  <IncidentRow key={`${row.project_id}:${row.id}`} row={row} />
                ))}
              </div>
            )}
            <div className={s.pagination}>
              <span className={s.caption}>Page {cursors.length} · up to 20 incidents per page</span>
              <div>
                <button
                  className={s.secondary}
                  disabled={cursors.length === 1 || history.isFetching}
                  onClick={() => setCursors((values) => values.slice(0, -1))}
                >
                  Previous
                </button>
                <button
                  className={s.secondary}
                  disabled={!history.data?.next_cursor || history.isFetching}
                  onClick={() =>
                    setCursors((values) => [...values, history.data?.next_cursor ?? undefined])
                  }
                >
                  Next
                </button>
              </div>
            </div>
          </section>
          <p className={s.footnote}>
            <LockKeyhole size={14} aria-hidden="true" /> Dashboard counts are recorded observations.
            Every recovery still requires fresh authorization and deployment checks.
          </p>
        </>
      )}
    </div>
  );
}

function Metric({ label, value, detail }: { label: string; value: number; detail: string }) {
  return (
    <div>
      <span>{label}</span>
      <strong>{value}</strong>
      <p>{detail}</p>
    </div>
  );
}
function ProjectCard({
  project,
  now,
  checking,
  onCheck,
}: {
  project: Project;
  now: number;
  checking: boolean;
  onCheck: () => void;
}) {
  const cooling =
    !!project.health_checked_at && now - Date.parse(project.health_checked_at) < 30000;
  return (
    <article className={s.projectCard}>
      <div className={s.cardHeading}>
        <span className={s.projectKind}>
          <FolderGit2 size={16} aria-hidden="true" />
          {project.kind === 'lambda'
            ? 'Lambda'
            : project.kind === 'cloudfront'
              ? 'Static website'
              : project.kind === 'ecs'
                ? 'ECS'
                : 'CodeDeploy'}
        </span>
        <span className={s.badge}>{project.status.replaceAll('_', ' ')}</span>
      </div>
      <h3>
        <Link to={project.href}>
          {project.name}
          <ArrowUpRight size={17} aria-hidden="true" />
        </Link>
      </h3>
      <p className={s.health}>
        <Activity size={18} aria-hidden="true" />
        {project.health === 'healthy'
          ? 'Healthy at last check'
          : project.health === 'failing'
            ? 'Degraded at last check'
            : project.health === 'dependency_failure'
              ? 'Dependency issue recorded'
              : 'Health not checked'}
      </p>
      <p className={s.caption}>
        {age(project.health_checked_at, now)} · {project.environment}
      </p>
      <dl className={s.releasePair}>
        <div>
          <dt>Current release</dt>
          <dd>{project.current_version ? version(project.current_version) : 'Unavailable'}</dd>
        </div>
        <div>
          <dt>Healthy release</dt>
          <dd>{project.healthy_version ? version(project.healthy_version) : 'Unavailable'}</dd>
        </div>
      </dl>
      <p className={s.caption}>
        {project.automatic_detection
          ? 'Automatic failure signals configured'
          : project.status === 'simulation'
            ? 'Local simulation connection'
            : 'Automatic detection not active'}
      </p>
      {(project.readiness ?? []).length > 0 && (
        <p className={s.readiness}>{project.readiness?.[0]}</p>
      )}
      <div className={s.projectActions}>
        <Link to={project.workspace_href ?? project.href} className={s.actionLink}>
          {project.workspace_href ? 'Open workspace' : 'Finish setup'}
          <ArrowRight size={15} aria-hidden="true" />
        </Link>
        <button
          className={s.textButton}
          disabled={checking || cooling || !project.workspace_href}
          onClick={onCheck}
        >
          <RefreshCw size={14} aria-hidden="true" />
          {checking ? 'Checking…' : cooling ? 'Check recorded' : 'Check health'}
        </button>
      </div>
    </article>
  );
}
function Trend({ days }: { days: Snapshot['trend'] }) {
  if (!days.some((day) => day.investigations))
    return (
      <div className={s.chartEmpty}>
        <Activity size={25} aria-hidden="true" />
        <p>Activity will appear after your first investigation.</p>
      </div>
    );
  const maximum = Math.max(1, ...days.map((day) => day.investigations));
  const width = 640 / days.length;
  return (
    <>
      <svg
        className={s.chart}
        viewBox="0 0 680 165"
        role="img"
        aria-label={`Daily investigations: ${days.map((day) => `${day.date}: ${day.investigations}, ${day.verified} verified`).join('; ')}`}
      >
        <line x1="16" y1="132" x2="664" y2="132" className={s.axis} />
        {days.map((day, index) => (
          <g key={day.date}>
            <rect
              x={20 + index * width}
              y={132 - (day.investigations / maximum) * 110}
              width={Math.max(2, width - 8)}
              height={(day.investigations / maximum) * 110}
              rx="3"
              className={s.totalBar}
            />
            <rect
              x={20 + index * width}
              y={132 - (day.verified / maximum) * 110}
              width={Math.max(2, width - 8)}
              height={(day.verified / maximum) * 110}
              rx="3"
              className={s.verifiedBar}
            />
          </g>
        ))}
        <text x="20" y="158">
          {days[0]?.date.slice(5)}
        </text>
        <text x="660" y="158" textAnchor="end">
          {days[days.length - 1]?.date.slice(5)}
        </text>
      </svg>
      <div className={s.legend}>
        <span>
          <i /> Investigations
        </span>
        <span>
          <i /> Verified recoveries
        </span>
      </div>
    </>
  );
}
function IncidentRow({ row }: { row: Incident }) {
  const expired = row.status === 'expired';
  const workspace = row.href.slice(0, row.href.lastIndexOf('/incidents/'));
  return (
    <article className={s.incident}>
      <div className={s.incidentTop}>
        <div>
          <span className={s.caption}>
            {row.project_name} · {origin(row.origin)}
          </span>
          <h3>
            <Link to={row.href}>{row.description || 'Recorded investigation'}</Link>
          </h3>
        </div>
        <span className={s.badge}>{status(row.status)}</span>
      </div>
      <div className={s.incidentMeta}>
        <time dateTime={row.created_at}>
          {new Date(row.created_at).toLocaleString([], {
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
          })}
        </time>
        {row.from_version && row.to_version && (
          <span>
            {version(row.from_version)} → {version(row.to_version)}
          </span>
        )}
        <Link to={row.href} className={s.actionLink}>
          View incident <ArrowUpRight size={14} aria-hidden="true" />
        </Link>
      </div>
      <details className={s.details}>
        <summary>Recorded details</summary>
        <p>{row.summary || 'No summary was recorded.'}</p>
        <dl className={s.smallMetrics}>
          <div>
            <dt>Recovery duration</dt>
            <dd>{duration(row.recovery_seconds)}</dd>
          </div>
          <div>
            <dt>Approval wait</dt>
            <dd>{duration(row.approval_wait_seconds)}</dd>
          </div>
          <div>
            <dt>Reported tokens (in / out)</dt>
            <dd>
              {row.input_tokens ?? '—'} / {row.output_tokens ?? '—'}
            </dd>
          </div>
        </dl>
        {(row.screening ?? []).length > 0 ? (
          <ul className={s.screening}>
            {row.screening?.map((check, n) => (
              <li key={`${check.checkpoint}:${n}`}>
                <ShieldCheck size={14} aria-hidden="true" /> {check.checkpoint}: {check.outcome}
              </li>
            ))}
          </ul>
        ) : (
          <p className={s.caption}>Screening details were not recorded for this incident.</p>
        )}
        {row.uncertain && (
          <p>A change may have completed. Open the incident to reconcile the recorded outcome.</p>
        )}
        {expired && (
          <Link className={s.actionLink} to={workspace} state={{ description: row.description }}>
            Start a fresh investigation <ArrowRight size={15} aria-hidden="true" />
          </Link>
        )}
      </details>
    </article>
  );
}
