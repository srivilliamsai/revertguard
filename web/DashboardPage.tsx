import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  CheckCheck,
  ChevronDown,
  FolderGit2,
  LockKeyhole,
  RefreshCw,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { ApiError } from './api';
import { operatorApi, operatorBlob, operatorPost } from './session';
import { statusLabels, type Session } from './types';
import type { components } from './generated/schema';
import s from './Dashboard.module.css';
import StatusBadge from './StatusBadge';
import { Dropdown, DropdownPanel } from './Dropdown';

type Snapshot = components['schemas']['DashboardSnapshot'];
type Incident = components['schemas']['DashboardIncident'];
type IncidentPage = components['schemas']['DashboardIncidentPage'];
type Project = components['schemas']['DashboardProject'];
type Window = '24h' | '7d' | '30d';
type Filters = { range: Window; project: string; status: string; q: string };
const periods = [
  { value: '24h', label: 'Last 24 hours' },
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' },
] as const;
const outcomes = [
  { value: '', label: 'All outcomes' },
  ...Object.entries(statusLabels).map(([value, label]) => ({ value, label })),
];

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
  const [allDates, setAllDates] = useState(false);
  const [search, setSearch] = useState('');
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [checking, setChecking] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [projectOptions, setProjectOptions] = useState<Project[]>([]);
  const [exportOpen, setExportOpen] = useState(false);
  const exportTrigger = useRef<HTMLButtonElement>(null);
  const exportPanelId = useId();
  const closeExport = useCallback(() => setExportOpen(false), []);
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
  historyParams.set('limit', '10');
  if (allDates) historyParams.set('range', 'all');
  if (filters.status) historyParams.set('status', filters.status);
  if (filters.q) historyParams.set('q', filters.q);
  const cursor = cursors[cursors.length - 1];
  if (cursor) historyParams.set('cursor', cursor);
  const history = useQuery({
    queryKey: ['dashboard-history', session?.owner, filters, allDates, cursor],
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
    exportTrigger.current?.focus({ preventScroll: true });
    closeExport();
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
        `Downloaded the ${format.toUpperCase()} report for the selected period and project.`,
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
          Sign in <ArrowRight size={16} aria-hidden="true" />
        </button>
      </section>
    );
  const data = dashboard.data;
  const exhausted = data?.budget.remaining === 0;
  const attention = [
    ...new Map(
      [...(data?.incidents ?? []), ...(data?.actions ?? [])].map((row) => [
        `${row.project_id}:${row.id}`,
        row,
      ]),
    ).values(),
  ]
    .filter((row) => row.status === 'awaiting_approval' || row.status === 'needs_review')
    .sort(
      (a, b) =>
        Number(a.status !== 'awaiting_approval') - Number(b.status !== 'awaiting_approval') ||
        (a.expires_at ?? Infinity) - (b.expires_at ?? Infinity),
    );
  return (
    <div className={s.page}>
      <header className={s.heading}>
        <div>
          <h1>Recovery dashboard</h1>
          <p>{session.mode === 'local' ? 'Local simulation' : 'AWS development'}</p>
        </div>
        <div className={s.headingActions}>
          {exhausted ? (
            <span className={s.caption}>New investigations unavailable</span>
          ) : (
            <Link className={s.primary} to="/app">
              Investigate incident <ArrowRight size={16} aria-hidden="true" />
            </Link>
          )}
        </div>
      </header>
      <div className={s.toolbar}>
        <div className={s.filters}>
          <Dropdown
            label="Period"
            value={filters.range}
            options={periods}
            onChange={(range) => filter({ range })}
          />
          <Dropdown
            label="Project"
            value={filters.project}
            options={[
              { value: '', label: 'All projects' },
              ...projectOptions.map((project) => ({ value: project.id, label: project.name })),
            ]}
            onChange={(project) => filter({ project })}
          />
        </div>
        <div className={s.exportActions}>
          <div
            onBlur={(event) => {
              if (!event.currentTarget.contains(event.relatedTarget)) closeExport();
            }}
            onKeyDown={(event) => {
              if (!exportOpen) return;
              if (event.key === 'Escape') {
                event.preventDefault();
                exportTrigger.current?.focus({ preventScroll: true });
                closeExport();
              }
              if (event.key === 'Tab') {
                const buttons = Array.from(event.currentTarget.querySelectorAll('button'));
                const index = buttons.findIndex((button) => button === event.target);
                const next = buttons[index + (event.shiftKey ? -1 : 1)];
                if (next) {
                  event.preventDefault();
                  next.focus({ preventScroll: true });
                }
              }
            }}
          >
            <button
              ref={exportTrigger}
              className={s.secondary}
              disabled={!data}
              aria-disabled={downloading || undefined}
              aria-expanded={exportOpen}
              aria-controls={exportOpen ? exportPanelId : undefined}
              onClick={() => {
                if (downloading) return;
                exportTrigger.current?.focus({ preventScroll: true });
                setExportOpen(!exportOpen);
              }}
            >
              <ArrowDownToLine className={s.exportIcon} size={15} aria-hidden="true" />
              {downloading ? 'Exporting…' : 'Export'}
              <ChevronDown className={s.disclosureArrow} size={16} aria-hidden="true" />
            </button>
            {exportOpen && (
              <DropdownPanel
                id={exportPanelId}
                role="group"
                aria-label="Export formats"
                anchor={exportTrigger}
                align="end"
                minWidth={280}
                className={s.exportPanel}
                onDismiss={closeExport}
              >
                <p>
                  Selected period and project. Status and search filters do not apply. Free text,
                  logs and approval data are excluded.
                </p>
                <button
                  className={s.secondary}
                  onClick={() => download('csv')}
                  disabled={downloading}
                >
                  CSV
                </button>
                <button
                  className={s.secondary}
                  onClick={() => download('json')}
                  disabled={downloading}
                >
                  JSON
                </button>
              </DropdownPanel>
            )}
          </div>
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
              Metrics and exports cover up to {data.coverage.limit} indexed records. Older incidents
              are available in history.
            </p>
          )}
          <div className={s.allowance} role="status">
            <span>
              Investigation allowance:{' '}
              <strong>{data.budget.remaining ?? 'Unknown'} remaining</strong>
              {data.budget.limit != null && ` of ${data.budget.limit}`}
            </span>
            {exhausted && <strong>Exhausted · existing records remain available</strong>}
          </div>
          <section className={s.attention} aria-label="Needs your attention">
            {attention.length === 0 ? (
              <p className={s.calm}>
                <ShieldCheck size={16} aria-hidden="true" /> Nothing waiting on you
              </p>
            ) : (
              <>
                <h2>Needs your attention</h2>
                <ul className={s.actionList}>
                  {attention.map((row) => (
                    <li key={`${row.project_id}:${row.id}`}>
                      <div>
                        <StatusBadge value={row.status} />
                        <strong>{row.project_name}</strong>
                        <p>
                          {row.uncertain
                            ? 'A change may have completed. Review the recorded outcome for reconciliation.'
                            : row.summary || row.description}
                        </p>
                        {row.status === 'awaiting_approval' && row.expires_at && (
                          <ReviewCountdown expires={row.expires_at} />
                        )}
                      </div>
                      <Link className={s.actionLink} to={row.href}>
                        {row.status === 'awaiting_approval' ? 'Review proposal' : 'Review incident'}{' '}
                        <ArrowRight size={16} aria-hidden="true" />
                      </Link>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>
          <section className={s.section} aria-labelledby="services-title">
            <div className={s.sectionHeading}>
              <div>
                <h2 id="services-title">Your services</h2>
              </div>
              <Link to="/app/projects" className={s.actionLink}>
                Manage projects <ArrowUpRight size={16} aria-hidden="true" />
              </Link>
            </div>
            <table className={s.table} aria-label="Services">
              <thead>
                <tr>
                  <th scope="col">Service</th>
                  <th scope="col">Health</th>
                  <th scope="col">Release</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.projects.map((project) => (
                  <ProjectRow
                    key={project.id}
                    project={project}
                    checkedAt={dashboard.dataUpdatedAt}
                    checking={checking === project.id}
                    onCheck={() => checkHealth(project)}
                  />
                ))}
              </tbody>
            </table>
            {!data.projects.length && (
              <p className={s.calm}>
                No services in this view. Choose another project or connect an application.
              </p>
            )}
          </section>
          <section className={s.section} aria-labelledby="history-title">
            <div className={s.sectionHeading}>
              <div>
                <h2 id="history-title">Incident history</h2>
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
              <label className={s.allDates}>
                <input
                  type="checkbox"
                  checked={allDates}
                  onChange={(event) => {
                    setAllDates(event.target.checked);
                    setCursors([undefined]);
                  }}
                />
                All dates
              </label>
              <Dropdown
                label="Status"
                value={filters.status}
                options={outcomes}
                className={s.statusFilter}
                onChange={(status) => filter({ status })}
              />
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
                <p>
                  {history.data.next_cursor
                    ? 'Choose Next to search older records.'
                    : 'Change the filters or start an investigation from Workspace.'}
                </p>
                <Link to="/app" className={s.actionLink}>
                  Open workspace <ArrowRight size={16} aria-hidden="true" />
                </Link>
              </div>
            ) : (
              <table className={`${s.table} ${s.historyTable}`} aria-label="Incident history">
                <thead>
                  <tr>
                    {['Incident', 'Status', 'Change', 'Created', 'Details'].map((label) => (
                      <th scope="col" key={label}>
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {history.data.items.map((row) => (
                    <IncidentRow key={`${row.project_id}:${row.id}`} row={row} />
                  ))}
                </tbody>
              </table>
            )}
            <div className={s.pagination}>
              <span className={s.caption}>Page {cursors.length} · up to 10 incidents per page</span>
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
          <details className={s.analytics}>
            <summary>Usage and analytics</summary>
            <div className={s.trendGrid}>
              <section className={s.card} aria-labelledby="usage-title">
                <h2 id="usage-title">Reported usage</h2>
                <dl className={s.smallMetrics}>
                  <div>
                    <dt>Input tokens</dt>
                    <dd>{data.metrics.input_tokens?.toLocaleString() ?? 'Unavailable'}</dd>
                  </div>
                  <div>
                    <dt>Output tokens</dt>
                    <dd>{data.metrics.output_tokens?.toLocaleString() ?? 'Unavailable'}</dd>
                  </div>
                  <div>
                    <dt>Investigations used</dt>
                    <dd>
                      {data.budget.used ?? 'Unknown'} / {data.budget.limit ?? 'Unknown'}
                    </dd>
                  </div>
                </dl>
                <p className={s.caption}>
                  {session.mode === 'local'
                    ? 'Deterministic simulation. No models or AWS accounts are called.'
                    : `Usage is available for ${data.metrics.usage_records} recorded investigations. These are reported harness tokens, not a complete AWS bill.`}
                </p>
                <p className={s.caption}>Allowance scope: {data.budget.scope}</p>
              </section>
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
          </details>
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
      <p className={s.srOnly}>{detail}</p>
    </div>
  );
}
function ReviewCountdown({ expires }: { expires: number }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (expires * 1000 <= Date.now()) return;
    const id = window.setInterval(() => {
      const next = Date.now();
      setNow(next);
      if (next >= expires * 1000) window.clearInterval(id);
    }, 1000);
    return () => window.clearInterval(id);
  }, [expires]);
  return (
    <span className={s.countdown}>
      {now < expires * 1000
        ? `${Math.ceil((expires * 1000 - now) / 1000)}s left to review`
        : 'Approval window ended. Refresh the record.'}
    </span>
  );
}
function ProjectRow({
  project,
  checkedAt,
  checking,
  onCheck,
}: {
  project: Project;
  checkedAt: number;
  checking: boolean;
  onCheck: () => void;
}) {
  const [now, setNow] = useState(Date.now());
  const cooldownEnd = project.health_checked_at ? Date.parse(project.health_checked_at) + 30000 : 0;
  useEffect(() => {
    setNow(Date.now());
    const delay = cooldownEnd - Date.now();
    if (delay > 0) {
      const id = window.setTimeout(() => setNow(Date.now()), delay + 10);
      return () => window.clearTimeout(id);
    }
  }, [cooldownEnd, checkedAt]);
  const cooling = now < cooldownEnd;
  const platform =
    { lambda: 'Lambda', cloudfront: 'Static website', ecs: 'ECS', codedeploy: 'CodeDeploy' }[
      project.kind
    ] ?? project.kind;
  return (
    <tr>
      <td data-label="Service">
        <Link className={s.serviceName} to={project.href}>
          {project.name}
        </Link>
        <small>
          {project.environment} · {platform}
        </small>
        {project.status !== 'active' && <small>{project.status.replaceAll('_', ' ')}</small>}
      </td>
      <td data-label="Health">
        <span className={s.health}>
          <Activity size={16} aria-hidden="true" />
          {project.health === 'healthy'
            ? 'Healthy at last check'
            : project.health === 'failing'
              ? 'Degraded at last check'
              : project.health === 'dependency_failure'
                ? 'Dependency issue recorded'
                : project.health_checked_at
                  ? 'Health unknown at last check'
                  : 'Health not checked'}
        </span>
        <small>{age(project.health_checked_at, Math.max(now, checkedAt))}</small>
      </td>
      <td data-label="Release">
        <span>Current {project.current_version ? version(project.current_version) : '—'}</span>
        <small>Healthy {project.healthy_version ? version(project.healthy_version) : '—'}</small>
      </td>
      <td data-label="Actions">
        <div className={s.projectActions}>
          <Link to={project.workspace_href ?? project.href} className={s.actionLink}>
            {project.workspace_href
              ? 'Open workspace'
              : project.status === 'paused'
                ? 'Manage connection'
                : 'Finish setup'}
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
        <small>
          {project.automatic_detection
            ? 'Automatic failure signals configured'
            : project.status === 'simulation'
              ? 'Local simulation connection'
              : project.readiness?.[0] || 'Automatic detection not active'}
        </small>
      </td>
    </tr>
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
  const [expanded, setExpanded] = useState(false);
  const detailsId = useId();
  const expired = row.status === 'expired';
  const workspace = row.href.slice(0, row.href.lastIndexOf('/incidents/'));
  return (
    <>
      <tr>
        <td data-label="Incident">
          <span className={s.caption}>
            {row.project_name} · {origin(row.origin)}
          </span>
          <h3>
            <Link to={row.href}>{row.description || 'Recorded investigation'}</Link>
          </h3>
        </td>
        <td data-label="Status">
          <StatusBadge value={row.status} />
        </td>
        <td data-label="Change">
          {row.from_version && row.to_version
            ? `${version(row.from_version)} → ${version(row.to_version)}`
            : '—'}
        </td>
        <td data-label="Created">
          <time dateTime={row.created_at}>
            {new Date(row.created_at).toLocaleString([], {
              month: 'short',
              day: 'numeric',
              hour: '2-digit',
              minute: '2-digit',
            })}
          </time>
        </td>
        <td data-label="Details">
          <button
            className={s.textButton}
            aria-expanded={expanded}
            aria-controls={detailsId}
            onClick={() => setExpanded(!expanded)}
          >
            Recorded details
            <ChevronDown className={s.disclosureArrow} size={16} aria-hidden="true" />
          </button>
        </td>
      </tr>
      <tr className={s.expandedRow} hidden={!expanded}>
        <td colSpan={5}>
          <div className={s.details} id={detailsId}>
            <p>{row.description}</p>
            <Link to={row.href} className={s.actionLink}>
              View incident <ArrowUpRight size={14} aria-hidden="true" />
            </Link>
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
              <p>
                A change may have completed. Open the incident to reconcile the recorded outcome.
              </p>
            )}
            {expired && (
              <Link
                className={s.actionLink}
                to={workspace}
                state={{ description: row.description }}
              >
                Start a fresh investigation <ArrowRight size={15} aria-hidden="true" />
              </Link>
            )}
          </div>
        </td>
      </tr>
    </>
  );
}
