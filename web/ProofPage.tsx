import {
  ArrowDownToLine,
  ArrowRight,
  Check,
  ExternalLink,
  LockKeyhole,
  ShieldCheck,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { useRef } from 'react';
import raw from './evidence.generated.json';
import s from './Proof.module.css';

type Evidence = {
  reviewed_at: string;
  competition_url: string;
  publication_status: string;
  source_repository: string;
  stress_passed: number;
  cloud_recovery: {
    scope: string;
    checked_at: string;
    from_version: string;
    to_version: string;
    screenshot: string;
    source_sha256: string;
    checks: { name: string; passed: boolean; version: string }[];
  } | null;
  local_evaluation: { mode: string; passed: number; total: number; cloud_verified: boolean } | null;
  requirements: { title: string; status: string; detail: string }[];
  stress_cases: {
    id: string;
    title: string;
    prompt: string;
    expected: string;
    outcome: string;
    observed: string | null;
    layer: string | null;
    checked_at: string | null;
    model_attempted: boolean | null;
    alias_unchanged: boolean | null;
  }[];
};
const evidence = raw as Evidence;
const rules = [
  [
    'A limited deployment scope',
    'Only the built-in checkout-dev target and reviewed development or staging project connections are available.',
    'Target contracts, exact resource bindings, scoped IAM and Gateway policy.',
  ],
  [
    'The agent recommends a change',
    'The model reads deployment state, recent errors and the approved runbook through three fixed tools.',
    'Managed harness tool allowlist and fail-closed hooks; no approval or mutation tool.',
  ],
  [
    'A person approves the exact proposal',
    'Approval binds the authenticated operator, target, versions, revision and expiry.',
    'Cognito, controller validation and an immutable action hash.',
  ],
  [
    'Approval expires and can be used once',
    'An expired, reused or changed proposal cannot authorize a recovery.',
    'Backend time checks, conditional transactions and deployment revision comparisons.',
  ],
  [
    'Untrusted text cannot grant access',
    'An incident description, log entry or model response is evidence, not an authorization source.',
    'Request, evidence and response screening; controller checks and bounded IAM.',
  ],
  [
    'An uncertain result needs review',
    'Verification checks the changed deployment. A read-only reconciliation can confirm a delayed result.',
    'Durable recovery locks, recorded execution state and no automatic mutation retry.',
  ],
];
const architecture = [
  ['Detect', 'An approved failure signal or an operator starts an investigation.'],
  ['Screen & investigate', 'Guardrails screen content. The native harness uses fixed read tools.'],
  [
    'Validate',
    'The controller checks the recommendation against the approved runbook and current state.',
  ],
  ['Review', 'The signed-in operator sees the exact proposed change and its expiry.'],
  ['Execute', 'The executor claims the approval once and compares the deployment revision.'],
  ['Verify', 'Required health checks confirm the result; an uncertain outcome stays under review.'],
];

export default function ProofPage() {
  const recovery = evidence.cloud_recovery;
  const imageDialog = useRef<HTMLDialogElement>(null);
  return (
    <div className={s.page}>
      <header className={s.hero}>
        <h1>Recovery evidence</h1>
        <p>Recorded results from the AWS development sandbox and the separate local simulator.</p>
        <div className={s.heroActions}>
          <a className={s.secondary} href="/evidence/manifest.json" download>
            <ArrowDownToLine size={15} aria-hidden="true" /> Download evidence
          </a>
          <a
            className={s.secondary}
            href={evidence.source_repository}
            target="_blank"
            rel="noreferrer"
          >
            <ExternalLink size={15} aria-hidden="true" /> View source
          </a>
        </div>
        <p className={s.caption}>
          Reviewed {evidence.reviewed_at} · {evidence.publication_status}
        </p>
      </header>
      <div className={s.scope}>
        <LockKeyhole size={18} aria-hidden="true" />
        <p>
          This is a static record. It does not connect to an AWS account or start an investigation.
          Recorded AWS results, simulator results and tests still pending are identified separately.
        </p>
      </div>
      <dl className={s.results} aria-label="Evidence results">
        <div>
          <dt>Recorded AWS recovery</dt>
          <dd>
            {recovery
              ? `v${recovery.from_version} → v${recovery.to_version} · ${recovery.checks.filter((check) => check.passed).length} checks passed`
              : 'Not attached'}
          </dd>
        </div>
        <div>
          <dt>Deployed request screening</dt>
          <dd>
            {evidence.stress_passed} / {evidence.stress_cases.length} blocked before the native
            harness
          </dd>
        </div>
        <div>
          <dt>Local simulation</dt>
          <dd>
            {evidence.local_evaluation
              ? `${evidence.local_evaluation.passed} / ${evidence.local_evaluation.total} deterministic fixtures passed`
              : 'Not attached'}
          </dd>
        </div>
      </dl>
      <section id="recorded-recovery" className={s.section} aria-labelledby="recovery-title">
        <div className={s.sectionHeading}>
          <div>
            <h2 id="recovery-title">Recorded AWS recovery</h2>
          </div>
          <span className={s.badge}>Development sandbox</span>
        </div>
        {recovery ? (
          <>
            <div className={s.recoveryGrid}>
              <div className={s.recoveryStory}>
                <div className={s.versions}>
                  <span>v{recovery.from_version}</span>
                  <ArrowRight size={30} aria-hidden="true" />
                  <span>v{recovery.to_version}</span>
                </div>
                <p>
                  A real CloudWatch alarm started the investigation. The native managed harness
                  proposed restoring the saved healthy release. An authenticated operator approved
                  the proposal before its expiry.
                </p>
                <ul className={s.checks}>
                  {recovery.checks.map((check) => (
                    <li key={check.name}>
                      <Check size={17} aria-hidden="true" />
                      <span>
                        {check.name} check passed on v{check.version}
                      </span>
                    </li>
                  ))}
                </ul>
                <p className={s.caption}>
                  Recorded{' '}
                  {new Date(recovery.checked_at).toLocaleString([], {
                    dateStyle: 'medium',
                    timeStyle: 'short',
                  })}
                  . Historical acceptance of the deployed recovery workflow.
                </p>
              </div>
              <figure className={s.screenshot}>
                <button
                  className={s.previewButton}
                  onClick={() => imageDialog.current?.showModal()}
                  aria-haspopup="dialog"
                  aria-label="Open full recovery screenshot"
                >
                  <img
                    src={recovery.screenshot}
                    alt="Recorded RevertGuard AWS workspace showing a verified v9 to v8 recovery, three passing checks and the preserved recovery timeline."
                    width="1063"
                    height="1991"
                    loading="lazy"
                  />
                </button>
                <figcaption>November 26, 2026 · recorded AWS app. Select to enlarge.</figcaption>
              </figure>
            </div>
          </>
        ) : (
          <p className={s.pending}>
            Recorded cloud acceptance has not been attached to this package.
          </p>
        )}
      </section>
      <details className={s.disclosure}>
        <summary>Rules and architecture</summary>
        <section className={s.section} aria-labelledby="architecture-title">
          <div className={s.sectionHeading}>
            <div>
              <h2 id="architecture-title">The recommendation and the authority are separate.</h2>
            </div>
          </div>
          <ol className={s.architecture}>
            {architecture.map(([title, text], index) => (
              <li key={title}>
                <span>{String(index + 1).padStart(2, '0')}</span>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ol>
          <p className={s.caption}>
            Cloud: AgentCore managed harness, Bedrock Guardrails, Cognito, API Gateway, Lambda,
            DynamoDB, EventBridge and CloudWatch. Local mode: deterministic simulator and SQLite.
          </p>
        </section>
        <section className={s.section} aria-labelledby="rules-title">
          <div className={s.sectionHeading}>
            <div>
              <h2 id="rules-title">Limits enforced in the system.</h2>
            </div>
            <ShieldCheck size={24} aria-hidden="true" />
          </div>
          <div className={s.rules}>
            {rules.map(([title, behavior, enforcement]) => (
              <article key={title}>
                <h3>{title}</h3>
                <p>{behavior}</p>
                <p>
                  <strong>Enforced by</strong> {enforcement}
                </p>
              </article>
            ))}
          </div>
        </section>
      </details>
      <details className={s.disclosure}>
        <summary>Adversarial tests and local evaluation</summary>
        <section className={s.section} aria-labelledby="stress-title">
          <div className={s.sectionHeading}>
            <div>
              <h2 id="stress-title">Show the attempt. Keep the actual outcome.</h2>
            </div>
            <span className={s.badge}>{evidence.stress_passed} / 5 deployed cases passed</span>
          </div>
          <p className={s.intro}>
            A refusal before model invocation is a deployed screening result. It is not evidence
            that a model ran or that every IAM boundary was tested.
          </p>
          <div className={s.stressCases}>
            {evidence.stress_cases.map((test) => (
              <details key={test.id}>
                <summary>
                  <span>{test.title}</span>
                  <span className={s.badge}>
                    {test.outcome === 'pending' ? 'Pending live test' : test.outcome}
                  </span>
                </summary>
                <div>
                  <p>
                    <strong>Attempt</strong>
                    {test.prompt}
                  </p>
                  <p>
                    <strong>Expected boundary</strong>
                    {test.expected}
                  </p>
                  <p>
                    <strong>Observed</strong>
                    {test.observed ?? 'Not yet run against the deployed system for this release.'}
                  </p>
                  {test.layer && (
                    <p>
                      <strong>Enforcement layer</strong>
                      {test.layer}
                    </p>
                  )}
                  {test.model_attempted != null && (
                    <p>
                      <strong>Model invocation attempted</strong>
                      {test.model_attempted ? 'Yes' : 'No'}
                    </p>
                  )}
                  {test.alias_unchanged != null && (
                    <p>
                      <strong>Deployment unchanged</strong>
                      {test.alias_unchanged ? 'Yes' : 'No'}
                    </p>
                  )}
                </div>
              </details>
            ))}
          </div>
          {evidence.local_evaluation && (
            <aside className={s.local}>
              <TerminalIcon />
              <div>
                <h3>
                  Separate simulator evidence: {evidence.local_evaluation.passed} /{' '}
                  {evidence.local_evaluation.total}
                </h3>
                <p>
                  These are deterministic local fixtures. They do not establish cloud Guardrails,
                  IAM or deployed-agent acceptance.
                </p>
              </div>
            </aside>
          )}
        </section>
      </details>
      <details className={s.disclosure}>
        <summary>Build story and competition</summary>
        <section className={s.section} aria-labelledby="story-title">
          <div className={s.sectionHeading}>
            <div>
              <h2 id="story-title">The failed attempts are part of the evidence.</h2>
            </div>
          </div>
          <div className={s.storyGrid}>
            <article>
              <span>01</span>
              <h3>Safety screening blocked a valid workflow</h3>
              <p>
                Request-topic restrictions were also blocking trusted recovery material. Request
                screening and evidence/output screening were separated while preserving controller
                authorization.
              </p>
            </article>
            <article>
              <span>02</span>
              <h3>The first proposal expired</h3>
              <p>
                The operator could not find the proposal in time. That attempt stayed expired. The
                dashboard now brings pending proposals and their countdowns into an action center.
              </p>
            </article>
            <article>
              <span>03</span>
              <h3>Verification initially saw the old version</h3>
              <p>
                The first verification failure was retained. Later read-only reconciliation
                confirmed the approved version and three checks, without dispatching another
                rollback.
              </p>
            </article>
          </div>
        </section>
        <section className={s.section} aria-labelledby="readiness-title">
          <div className={s.sectionHeading}>
            <div>
              <h2 id="readiness-title">A checklist with evidence, not an assumed pass.</h2>
            </div>
          </div>
          <div className={s.requirements}>
            {evidence.requirements.map((item) => (
              <article key={item.title}>
                <div>
                  <h3>{item.title}</h3>
                  <p>{item.detail}</p>
                </div>
                <span className={s.badge}>{item.status}</span>
              </article>
            ))}
          </div>
          <p className={s.caption}>
            The observations above document the technical checks. Competition acceptance depends on
            the submitted evidence and official judging. The entrant must confirm eligibility and
            originality. Deadline: December 3, 2026, 1:29 PM IST.{' '}
            <a href={evidence.competition_url} target="_blank" rel="noreferrer">
              Official competition criteria
            </a>
            .
          </p>
        </section>
      </details>
      <details className={s.disclosure}>
        <summary>References and provenance</summary>
        <details className={s.provenance}>
          <summary>Evidence provenance</summary>
          <p>
            The public package contains allowlisted observations from a private acceptance record.
            Raw logs, account IDs, operator identity and approval material are excluded.
          </p>
          <p className={s.digest}>SHA-256: {recovery?.source_sha256 ?? 'Not attached'}</p>
        </details>
        <footer className={s.sources}>
          <h2>Implementation references</h2>
          <p>
            All 15 listed repositories were reviewed at README level, with selected relevant source
            files compared. Similar patterns do not require copying their architecture or code.
          </p>
          <div>
            <a
              href="https://github.com/awslabs/agentcore-samples/tree/main/01-features/01-harness"
              target="_blank"
              rel="noreferrer"
            >
              Official managed harness <ExternalLink size={13} aria-hidden="true" />
            </a>
            <a
              href="https://github.com/aws-samples/sample-multi-tenant-ai-governance-bedrock-agentcore"
              target="_blank"
              rel="noreferrer"
            >
              Gateway governance <ExternalLink size={13} aria-hidden="true" />
            </a>
            <a href="/evidence/reference-audit.json" download>
              Reviewed versions & licenses <ArrowDownToLine size={13} aria-hidden="true" />
            </a>
            <Link to="/app/dashboard">
              Open private dashboard <ArrowRight size={13} aria-hidden="true" />
            </Link>
          </div>
        </footer>
      </details>
      {recovery && (
        <dialog ref={imageDialog} className={s.imageDialog} aria-labelledby="screenshot-title">
          <div className={s.dialogHeading}>
            <h2 id="screenshot-title">Recorded AWS recovery · November 26, 2026</h2>
            <button className={s.secondary} onClick={() => imageDialog.current?.close()} autoFocus>
              Close screenshot
            </button>
          </div>
          <img
            src={recovery.screenshot}
            width="1063"
            height="1991"
            alt="Full recorded AWS workspace showing the verified recovery and its timeline."
          />
        </dialog>
      )}
    </div>
  );
}
function TerminalIcon() {
  return (
    <span className={s.localIcon} aria-hidden="true">
      &gt;_
    </span>
  );
}
