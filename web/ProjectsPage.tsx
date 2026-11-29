import { useState } from 'react';
import { NavLink, useNavigate, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { operatorApi, operatorPost } from './session';
import { runtime } from './runtime';
import { Dropdown } from './Dropdown';
import type { Session } from './types';
import {
  connectionFields,
  providerNames,
  projectStatus,
  type Project,
  type Provider,
  type Release,
} from './projects';
import s from './App.module.css';
import p from './Projects.module.css';

const platforms = (Object.keys(providerNames) as Provider[]).map((value) => ({
  value,
  label: providerNames[value],
}));
const environments = [
  { value: 'development', label: 'Development' },
  { value: 'staging', label: 'Staging' },
] as const;
type Environment = (typeof environments)[number]['value'];

export default function ProjectsPage({
  session,
  loading,
  onEnter,
}: {
  session?: Session;
  loading: boolean;
  onEnter: () => void;
}) {
  const query = useQueryClient();
  const navigate = useNavigate();
  const { projectId } = useParams();
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [provider, setProvider] = useState<Provider>('lambda');
  const [environment, setEnvironment] = useState<Environment>('development');
  const [healthOpen, setHealthOpen] = useState(false);
  const [signalsOpen, setSignalsOpen] = useState(false);
  const [setupSteps, setSetupSteps] = useState<string[]>([]);
  const projects = useQuery({
    queryKey: ['projects'],
    queryFn: ({ signal }) => operatorApi<Project[]>(query, '/projects', { signal }),
    enabled: !!session,
  });
  const project = projects.data?.find((item) => item.id === projectId);
  const releases = useQuery({
    queryKey: ['project-releases', projectId],
    queryFn: ({ signal }) =>
      operatorApi<Release[]>(query, `/projects/${projectId}/releases`, { signal }),
    enabled: !!session && !!project,
  });
  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    setError('');
    try {
      await action();
      await Promise.all([
        query.invalidateQueries({ queryKey: ['projects'] }),
        query.invalidateQueries({ queryKey: ['project-releases', projectId] }),
        query.invalidateQueries({ queryKey: ['workspace-connection', session?.owner, projectId] }),
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save. Please try again.');
      if (creating) {
        setHealthOpen(true);
        setSignalsOpen(true);
      }
    } finally {
      setBusy(false);
    }
  }
  async function connect(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    await act(async () => {
      const connection: Record<string, string> = { kind: provider };
      for (const field of connectionFields[provider])
        connection[field.key] = String(values.get(field.key) ?? '').trim();
      const event_sources = (['cloudwatch', 'codepipeline'] as const).flatMap((kind) => {
        const name = String(values.get(kind) ?? '').trim();
        return name ? [{ kind, name }] : [];
      });
      let healthChecks: unknown;
      try {
        healthChecks = JSON.parse(String(values.get('health_checks')));
      } catch {
        throw new Error('Health-check JSON is invalid. Correct the JSON and save again.');
      }
      const result = await operatorPost<Project>(query, '/projects', {
        id: values.get('id'),
        name: values.get('name'),
        account_id: values.get('account_id'),
        region: values.get('region'),
        environment: values.get('environment'),
        connection,
        log_group: values.get('log_group'),
        health_checks: healthChecks,
        event_sources,
      });
      setCreating(false);
      navigate(`/app/projects/${result.id}`);
    });
  }
  async function downloadPlan() {
    if (!project) return;
    await act(async () => {
      const plan = await operatorApi<{ requirements: string[] }>(
        query,
        `/projects/${project.id}/connection-plan`,
      );
      setSetupSteps(plan.requirements);
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(plan, null, 2)], { type: 'application/json' }),
      );
      const link = document.createElement('a');
      link.href = url;
      link.download = `${project.id}-connection-plan.json`;
      link.click();
      URL.revokeObjectURL(url);
    });
  }
  if (loading) return <section className={s.empty}>Loading projects…</section>;
  if (!session)
    return (
      <section className={s.login}>
        <h1>Open your workspace</h1>
        <p>Sign in to manage your project connections.</p>
        <button className={s.button} onClick={onEnter}>
          Sign in
        </button>
      </section>
    );
  const defaultChecks =
    provider === 'lambda'
      ? ['health', 'business', 'contract'].map((name) => ({
          name,
          transport: 'lambda',
          payload: { check: name },
          expected: { statusCode: 200, healthy: true },
        }))
      : ['health', 'business', 'contract'].map((name) => ({
          name,
          transport: 'https',
          payload: {},
          url: `https://your-app.example.com/health/${name}`,
          expected: { healthy: true },
        }));
  return (
    <>
      {projectId && (
        <NavLink className={p.back} to="/app/projects">
          Back to projects
        </NavLink>
      )}
      <section className={s.workspaceHeading}>
        <div>
          <h1>{project?.name ?? 'Projects'}</h1>
          <p>
            {project
              ? 'Manage the connection and the release you can recover to.'
              : 'Connect an application and define how a healthy recovery is verified.'}
          </p>
        </div>
        {!projectId && (
          <button
            className={s.button}
            onClick={() => {
              if (!creating) setEnvironment('development');
              setCreating(!creating);
            }}
          >
            {creating ? 'Close form' : 'Connect project'}
          </button>
        )}
      </section>
      {runtime.mode === 'local' && (
        <div className={p.notice}>
          <strong>Local simulation.</strong> Connections and failure signals here demonstrate the
          workflow. AWS resources are not accessed.
        </div>
      )}
      {(error || projects.isError) && (
        <div className={s.error} role="alert">
          {error || projects.error?.message}
        </div>
      )}
      {projectId && !project && !projects.isPending && !projects.isError && (
        <section className={s.empty}>
          <h2>Project not found</h2>
          <p>Choose a project from your connections.</p>
        </section>
      )}
      {creating && (
        <section className={s.card}>
          <div className={s.cardHeading}>
            <h2>Connect an application</h2>
          </div>
          <form
            className={s.form}
            onSubmit={connect}
            onInvalidCapture={(event) => {
              const node = event.target as HTMLElement;
              const disclosure = node.closest('details');
              if (disclosure) disclosure.open = true;
            }}
          >
            <fieldset className={p.group}>
              <legend>Project</legend>
              <div className={p.columns}>
                <Field label="Project name" name="name" placeholder="Payments API" required />
                <Field
                  label="Project ID"
                  name="id"
                  placeholder="payments-dev"
                  pattern="[a-z][a-z0-9-]{2,47}"
                  required
                />
              </div>
            </fieldset>
            <fieldset className={p.group}>
              <legend>Deployment</legend>
              <div className={p.columns}>
                <Dropdown
                  className={p.dropdown}
                  label="Deployment platform"
                  value={provider}
                  options={platforms}
                  onChange={setProvider}
                />
                <Field
                  label="AWS account ID"
                  name="account_id"
                  placeholder="12 digits"
                  pattern="[0-9]{12}"
                  required
                />
                <Field label="AWS region" name="region" defaultValue="us-east-1" required />
                <Dropdown
                  className={p.dropdown}
                  name="environment"
                  label="Environment"
                  value={environment}
                  options={environments}
                  onChange={setEnvironment}
                />
                {connectionFields[provider].map((field) => (
                  <Field
                    key={`${provider}-${field.key}`}
                    label={field.label}
                    name={field.key}
                    placeholder={field.example}
                    defaultValue={
                      field.key === 'alias'
                        ? 'dev'
                        : field.key === 'release_prefix'
                          ? 'releases/'
                          : undefined
                    }
                    required
                  />
                ))}
                <Field
                  label="CloudWatch log group"
                  name="log_group"
                  placeholder="/aws/lambda/payments-dev"
                  required
                />
              </div>
            </fieldset>
            <p className={p.hint}>
              Keep credentials in AWS. Connection permissions are reviewed separately. ECS and
              CodeDeploy deployments must use the project deployment guard.
            </p>
            <fieldset className={p.group}>
              <legend>Health checks</legend>
              <p className={p.hint}>
                Three required checks verify service health, business behavior and the release
                contract.
              </p>
              <details
                className={p.details}
                open={healthOpen}
                onToggle={(event) => setHealthOpen(event.currentTarget.open)}
              >
                <summary>Advanced health-check JSON</summary>
                <div className={p.field}>
                  <label htmlFor="health_checks">Health and business checks</label>
                  <textarea
                    key={provider}
                    id="health_checks"
                    name="health_checks"
                    rows={10}
                    defaultValue={JSON.stringify(defaultChecks, null, 2)}
                    required
                  />
                  <p className={p.hint}>
                    Each check needs a unique name and expected response fields. HTTPS checks must
                    return the release version and use public URLs without authentication data.
                  </p>
                </div>
              </details>
            </fieldset>
            <details
              className={p.details}
              open={signalsOpen}
              onToggle={(event) => setSignalsOpen(event.currentTarget.open)}
            >
              <summary>Optional failure signals</summary>
              <p className={p.hint}>
                An approved alarm or pipeline can start an investigation. A person still approves
                recovery.
              </p>
              <div className={p.columns}>
                <Field label="CloudWatch alarm name (optional)" name="cloudwatch" />
                <Field label="CodePipeline name (optional)" name="codepipeline" />
              </div>
            </details>
            <button className={s.button} disabled={busy}>
              {busy ? 'Saving…' : 'Save connection'}
            </button>
          </form>
        </section>
      )}
      {project ? (
        <div className={p.layout}>
          <section className={s.card}>
            <div className={s.cardHeading}>
              <h2>Saved releases</h2>
            </div>
            <p className={p.hint}>
              Save immutable release identifiers. Select a tested healthy release as the recovery
              destination.
            </p>
            <form
              className={s.form}
              onInvalidCapture={(event) => {
                const details = (event.target as HTMLElement).closest('details');
                if (details) details.open = true;
              }}
              onSubmit={(event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                void act(() =>
                  operatorPost(query, `/projects/${project.id}/releases`, {
                    label: form.get('label'),
                    version: form.get('version'),
                    artifact: JSON.parse(String(form.get('artifact') || '{}')),
                  }),
                );
              }}
            >
              <Field label="Release label" name="label" placeholder="Stable release" required />
              <Field
                label="Immutable release version"
                name="version"
                placeholder={
                  project.connection.kind === 'lambda'
                    ? '8'
                    : 'Pinned task definition, versioned bundle or release path'
                }
                required
              />
              {project.connection.kind !== 'lambda' && (
                <details className={p.details} open={!!error}>
                  <summary>Advanced release artifact JSON</summary>
                  <div className={p.field}>
                    <label htmlFor="artifact">Release artifact details</label>
                    <textarea
                      id="artifact"
                      name="artifact"
                      defaultValue={JSON.stringify(
                        project.connection.kind === 'ecs'
                          ? { health_version: 'v1', task_role_arn: null, execution_role_arn: null }
                          : project.connection.kind === 'cloudfront'
                            ? { health_version: 'v1', manifest_version: '', sha256: '' }
                            : {
                                health_version: 'v1',
                                s3_location: {
                                  bucket: '',
                                  key: 'releases/app.zip',
                                  version: '',
                                  bundleType: 'zip',
                                  eTag: '',
                                },
                              },
                        null,
                        2,
                      )}
                      required
                    />
                  </div>
                </details>
              )}
              <button className={s.button} disabled={busy}>
                {busy ? 'Saving…' : 'Save release'}
              </button>
            </form>
            {releases.isError && (
              <div className={s.error} role="alert">
                {releases.error.message}
              </div>
            )}
            {releases.data?.map((release) => (
              <div key={release.id} className={p.release}>
                <strong>{release.label}</strong>
                <span className={p.version}>{release.version}</span>
                <span className={s.tag}>
                  {release.id === project.healthy_release_id
                    ? 'Healthy recovery release'
                    : release.verification === 'simulation'
                      ? 'Simulated release'
                      : release.verification}
                </span>
                {release.id !== project.healthy_release_id && (
                  <button
                    className={s.button}
                    disabled={busy}
                    onClick={() =>
                      void act(() =>
                        operatorPost(query, `/projects/${project.id}/healthy-release`, {
                          release_id: release.id,
                          expected_revision: project.revision,
                        }),
                      )
                    }
                  >
                    Use as healthy release
                  </button>
                )}
              </div>
            ))}
            {!releases.isPending && !releases.data?.length && (
              <p className={p.hint}>Your saved releases will appear here.</p>
            )}
          </section>
          <aside className={s.card}>
            <div className={s.cardHeading}>
              <h2>Connection</h2>
              <span className={s.tag}>{projectStatus[project.status]}</span>
            </div>
            <dl className={s.definitionList}>
              <div>
                <dt>Platform</dt>
                <dd>{providerNames[project.connection.kind]}</dd>
              </div>
              <div>
                <dt>Environment</dt>
                <dd>{project.environment}</dd>
              </div>
              <div>
                <dt>Region</dt>
                <dd>{project.region}</dd>
              </div>
            </dl>
            <p className={p.nextAction}>
              <strong>
                {project.status === 'paused'
                  ? 'Connection paused'
                  : project.healthy_release_id
                    ? 'Recovery release saved'
                    : 'Setup required'}
              </strong>
              <br />
              {project.status === 'paused'
                ? 'Resume the connection to make recovery available.'
                : !project.healthy_release_id
                  ? 'Next: save and verify a healthy release.'
                  : project.readiness[0] || 'Open Workspace to review incidents.'}
            </p>
            <details className={p.details}>
              <summary>Connection requirements</summary>
              {project.readiness.map((note) => (
                <p className={p.hint} key={note}>
                  {note}
                </p>
              ))}
            </details>
            <div className={p.actions}>
              <button
                className={`${s.button} ${s.secondary}`}
                disabled={busy}
                onClick={() => void downloadPlan()}
              >
                Download setup plan
              </button>
              {project.healthy_release_id && project.status !== 'paused' && (
                <NavLink className={s.button} to={`/app/projects/${project.id}/workspace`}>
                  Open recovery workspace
                </NavLink>
              )}
              {project.status !== 'paused' && (
                <button
                  className={`${s.button} ${s.secondary}`}
                  disabled={busy}
                  onClick={() =>
                    void act(() =>
                      operatorPost(query, `/projects/${project.id}/pause`, {
                        expected_revision: project.revision,
                      }),
                    )
                  }
                >
                  Pause connection
                </button>
              )}
              {project.status === 'paused' && project.healthy_release_id && (
                <button
                  className={s.button}
                  disabled={busy}
                  onClick={() =>
                    void act(() =>
                      operatorPost(query, `/projects/${project.id}/resume`, {
                        expected_revision: project.revision,
                      }),
                    )
                  }
                >
                  Resume connection
                </button>
              )}
              {runtime.mode === 'local' &&
                project.status === 'simulation' &&
                project.healthy_release_id && (
                  <button
                    className={`${s.button} ${s.secondary}`}
                    disabled={busy}
                    onClick={() =>
                      void act(async () => {
                        const result = await operatorPost<{ incident_id: string }>(
                          query,
                          `/projects/${project.id}/local/failure`,
                          { event_id: crypto.randomUUID() },
                        );
                        navigate(
                          `/app/projects/${project.id}/workspace/incidents/${result.incident_id}`,
                        );
                      })
                    }
                  >
                    Simulate failed deployment
                  </button>
                )}
            </div>
            {setupSteps.length > 0 && (
              <details className={p.details} open>
                <summary>Downloaded setup steps</summary>
                <ol className={p.hint}>
                  {setupSteps.map((step) => (
                    <li key={step}>{step}</li>
                  ))}
                </ol>
              </details>
            )}
            {project.event_sources.length > 0 && (
              <>
                <h3>Failure signals</h3>
                {project.event_sources.map((source) => (
                  <p key={`${source.kind}-${source.name}`} className={p.hint}>
                    {source.kind}: {source.name}
                  </p>
                ))}
              </>
            )}
          </aside>
        </div>
      ) : (
        !projectId && (
          <section className={s.card}>
            <div className={s.cardHeading}>
              <h2>Your connections</h2>
            </div>
            <div className={p.row}>
              <div>
                <NavLink to="/app">Checkout API</NavLink>
                <p>Built-in development recovery target</p>
              </div>
              <span className={s.tag}>
                {runtime.mode === 'cloud' ? 'AWS sandbox' : 'Local simulation'}
              </span>
            </div>
            {projects.data?.map((item) => (
              <div className={p.row} key={item.id}>
                <div>
                  <NavLink to={`/app/projects/${item.id}`}>{item.name}</NavLink>
                  <p>
                    {providerNames[item.connection.kind]} · {item.environment}
                  </p>
                </div>
                <span className={s.tag}>{projectStatus[item.status]}</span>
              </div>
            ))}
            {!projects.isPending && !projects.data?.length && (
              <p className={p.hint}>
                Connect another application to add its releases and recovery checks.
              </p>
            )}
          </section>
        )
      )}
    </>
  );
}

function Field({
  label,
  name,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & { label: string; name: string }) {
  return (
    <div className={p.field}>
      <label htmlFor={name}>{label}</label>
      <input {...props} id={name} name={name} />
    </div>
  );
}
