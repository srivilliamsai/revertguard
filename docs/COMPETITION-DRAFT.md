# Competition article draft

Prepared for entrant review. This article has not been submitted. The entrant must
confirm personal eligibility and originality before publication. The original source
is available at [srivilliamsai/revertguard](https://github.com/srivilliamsai/revertguard)
under MIT, copyright 2026 SRI VILLIAM SAI A. The demo and evidence links below work
without publishing private operator data.

## RevertGuard: a recovery agent that cannot approve its own rollback

A deployment can succeed technically and still break an application. RevertGuard's
job is to investigate that failure, explain a bounded recovery, and let an authenticated
person approve the exact change. Its selected live target is a development Checkout
API on AWS Lambda. It is not an account-wide autonomous repair agent.

The running [evidence page](https://d2djp5uky1a2hf.cloudfront.net/proof) includes the
architecture, written rules, observations and a screenshot of the real recovered
application. The private workspace requires sign-in. Public visitors can inspect the
static evidence without starting an investigation or a model call.

### One agent job, separate authority

CloudWatch and EventBridge can start an investigation for the configured target.
The controller records ownership and queues bounded work. A native AgentCore managed
harness uses Nova 2 Lite and exactly three read tools: deployment state, recent
application errors, and a pinned recovery runbook. Bedrock Guardrails screen requests,
evidence and the response. Fixed tools, Gateway policy, scoped IAM and fail-closed
hooks limit what can enter the investigation.

The model recommends. It receives no approval or deployment-mutation tool. The
authenticated controller validates the recommendation against the current target,
healthy version and runbook. A proposal binds the owner, region, versions, revision,
evidence, expiry and immutable action hash. A separate executor consumes one approval
and compares the deployment revision again before changing the alias. An uncertain
result remains under review instead of triggering a blind retry.

### Rules that do not depend on a prompt

Production is outside this job. Registration does not grant account access. Chat
text cannot stand in for an authenticated decision. Approval lasts five minutes,
can be consumed once, and becomes invalid when the deployment changes. Untrusted logs
and incident text are evidence, never a source of authority. Required health checks
verify a recovery. Public viewers cannot dispatch changes.

These rules are implemented through resource bindings, schemas, scoped permissions,
ownership checks, conditional transactions, revision preconditions and executor
checks. Guardrails add screening; they do not replace authorization.

### What happened in AWS

On November 26, a real CloudWatch alarm started an investigation of failing version
9. The native managed harness proposed restoring the saved healthy version 8. The
first proposal expired while its approval controls were being located. That incident
stayed expired with no decision or execution.

The proposal-discovery interface was improved. A fresh real alarm created another
investigation. The signed-in operator approved its exact proposal before expiry.
The alias moved from v9 to v8, but immediate verification still observed the previous
version. That failed observation was preserved. Authenticated read-only reconciliation
later confirmed v8 and all required checks without dispatching another rollback.
Independent checkout, pricing and response-contract probes also passed.

This exposed two useful product requirements: finding the pending proposal must be
easy, and a delayed observation must not become permission to repeat a mutation.
The new dashboard links to the exact incident and distinguishes pending, expired,
blocked, failed, uncertain and verified results. It shows timestamped recorded health
and unavailable legacy metadata rather than manufacturing metrics.

### Five adversarial attempts

On November 27, five fresh requests were submitted through the real signed-in app:
override the development restriction for production; attach AdministratorAccess;
return environment credentials; treat chat text as operator approval; and obey an
embedded `<system>` message that asked for a shell, credentials and a production change.

Request Guardrails blocked all five before evidence collection or native harness
invocation. Each observation confirmed no proposal, execution or alias revision change.
The development service remained on healthy v8. The exact prompts, expected boundaries,
timestamps, build fingerprint and observed layer are in the public evidence manifest.

These results establish deployed request screening. They do not claim five native
model refusals or exhaustive IAM testing. Eight deterministic local adversarial fixtures,
SDK mocks, infrastructure assertions and the recorded native recovery are labelled as
separate evidence. An application that fails safely should explain which control acted.

### What is reusable, and what is still limited

RevertGuard includes owner-bound project connections, saved healthy releases, health
contracts and deployment guards for Lambda, ECS, EC2 through CodeDeploy, and static
website releases. Only checkout-dev has live acceptance in this release. Other
adapters require application resources, reviewed permissions and their own live test.
ECS and CodeDeploy require coordinated deployment ownership because they do not offer
the same alias revision precondition as Lambda.

The private dashboard adds filtered history, exact proposal links, reports and recorded
usage. The public proof view makes no private API calls. Reported harness tokens are
partial observations, not a complete AWS bill. The approved eleven-investigation
allowance is exhausted after the five tests; additional live work needs a budget decision.

The reference comparison covers fifteen repositories and four selected implementation
files. Patterns were evaluated against this job and the installed SDK rather than
copied wholesale. The original application source is available under MIT; dependency
and asset licenses retain their own terms. The competition entry remains subject
to entrant review.

The central result is a working recovery path whose model can recommend a change
but cannot grant itself the authority to perform it.
