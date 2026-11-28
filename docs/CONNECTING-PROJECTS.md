# Connect an application to RevertGuard

RevertGuard protects explicitly connected development or staging deployments. It
does not discover and modify every application in an AWS account. Bedrock reads
bounded evidence and recommends an action; the signed-in operator approves an
exact change before the executor performs it.

The default local app is a deterministic simulation. Its project connections,
failure signals and recoveries do not access AWS or invoke a model. AWS mode uses
an AgentCore managed harness, fixed read tools and fail-closed hooks.

## Supported deployment units

| Platform                             | Saved recovery release                                                   | Execution precondition                                                                  |
| ------------------------------------ | ------------------------------------------------------------------------ | --------------------------------------------------------------------------------------- |
| Lambda API                           | Published numeric function version                                       | Alias revision and version; `UpdateAlias` with `RevisionId`                             |
| ECS rolling service                  | Task-definition ARN, digest-pinned images and exact task/execution roles | Stable ECS deployment and the shared project deployment guard                           |
| EC2 through CodeDeploy               | S3 bundle key, S3 version, ETag and bundle type                          | EC2/On-Premises in-place group, stable deployment and shared guard                      |
| Static S3 website through CloudFront | Sealed release prefix and pinned manifest                                | Distribution ETag; change only the registered origin path, then invalidate viewer paths |

ECS and CodeDeploy do not have Lambda's update revision precondition. All deployment
writers must use the shared guard. Uncoordinated deployment writers, blue/green
controllers and unsettled deployments require manual review. RevertGuard does not
accept SSH commands or arbitrary repair scripts.

Each project represents one deployment unit. A website frontend, a container API
and a database migration are different units; this implementation does not roll
back database schemas or coordinate a release across several services.

## Application preparation

1. Keep a tested, immutable healthy release and a development/staging environment.
2. Add read-only health, business and response-contract checks. They must not
   perform payments or other external writes.
3. For Lambda, handle `{"check":"health"}`, `{"check":"business"}` and
   `{"check":"contract"}`; `checkout` and `pricing` are also supported check names.
   Configure expected response fields in the connection. The AWS invocation must
   report the published version, and any returned `version` must agree with it.
4. For HTTP targets, expose public HTTPS GET endpoints returning JSON with a
   `version` field and the configured expected fields. Record that version as
   `health_version`. URLs cannot include credentials, query strings or redirects;
   private or mixed public/private DNS results are rejected. Private VPC-only
   health endpoints need an additional private-network adapter.
5. Choose the application's CloudWatch log group. Configure an appropriate
   CloudWatch failure alarm and/or provide its CodePipeline name. An alarm must
   represent the application's actual failure condition, such as API errors.

For example, a business check can return
`{"healthy":true,"version":"release-8","currency":"USD","quote_total":3998}`.
Configure the currency and quote total as expected fields as well as `healthy`.

## Setup in the application

1. Sign in, open **Projects**, then choose **Connect project**.
2. Enter the account, region, deployment platform, exact resource names, log group,
   health checks and failure-signal sources. Registration grants no AWS access.
3. Save a healthy release. Release identifiers are unique and immutable; a saved
   record cannot be rewritten into another artifact.
4. Download the setup plan. It includes the configuration digest, owned project
   key, releases, exact read/execution policies and connection requirements. The
   plan includes at most eight releases, preserving the selected healthy release.
5. Review the resources and IAM permissions with the AWS owner. Apply owner IAM
   setup separately from application deployment. New connections need a reviewed runtime
   boundary and the setup permissions for their dedicated native harness/Gateway;
   an existing-stack policy may have retired those initial provisioning grants.
   Policy-size limits are a gate, not a reason to replace restricted permissions
   with administrator access.
6. Build and synthesize the concrete connection configuration locally:

   ```sh
   npm run check
   npm run cloud:build
   npm run cloud:check
   REVERTGUARD_CONNECTION_PLANS=/absolute/path/project-connection-plan.json \
     CDK_DEFAULT_ACCOUNT=YOUR_AWS_ACCOUNT_ID CDK_DEFAULT_REGION=us-east-1 \
     node_modules/.bin/cdk synth --strict --no-lookups \
     --output .cloud-build/connected-cdk.out
   ```

   Replace `YOUR_AWS_ACCOUNT_ID` with the account in the reviewed connection plan.
   This account-bound command uses CDK directly. The `cloud:synth` npm script uses
   a placeholder account for offline infrastructure checks.

   The manifest loader validates the contracts and recomputes IAM documents; it
   does not trust policy statements supplied in downloaded JSON. Up to three
   reviewed project bindings can be supplied as an array. Review the actual
   synthesized infrastructure, IAM policy quotas and deployment diff before
   deploying the frozen assembly with the configured deployment identity.

7. After the AWS connection is deployed, choose **Use as healthy release**. This
   runs the required checks and verifies the artifact. Lambda can test an inactive
   published control version directly. HTTP releases must be verified while
   actually serving traffic; subsequent recovery checks use that recorded
   verification plus immutable artifact checks, followed by fresh checks after
   recovery. A non-running release is never reported as having fresh HTTP tests.
8. Open its recovery workspace. **Pause connection** prevents new recovery work;
   an executing recovery must finish or be reconciled first. Resuming or changing
   the healthy release invalidates older project configuration revisions.

Validate the exact application and deployment adapter in its intended environment
before relying on recovery. Simulator and SDK-mocked behavior do not establish live
AWS permissions or application health.

## ECS and CodeDeploy CI guard

The synthesized stack outputs a dedicated guard function ARN. Give the CI identity
only `lambda:InvokeFunction` on that exact ARN in addition to its existing
application deployment permissions. CI does not receive write access to the
approval or incident table.

Before deployment, acquire the guard with a unique CI run ID:

```sh
.venv/bin/python scripts/deployment-guard.py acquire \
  --plan /absolute/path/project-connection-plan.json \
  --broker-arn arn:aws:lambda:us-east-1:123456789012:function:RevertGuardDev-PROJECTKEY-guard \
  --profile your-ci-profile --run-id pipeline-run-123
```

After the deployment is stable, use `release` with the same run ID and
`--expected-version` set to its exact task-definition ARN or versioned bundle URI.
The broker checks the current deployment twice and conditionally releases only a
CI deployment lease. It cannot release an executing recovery's lock. There is no
automatic timed takeover or force-release command. A crashed deployment keeps its
guard until its state is reviewed and reconciled.

## Sealed website releases

Upload all files into a distinct prefix such as `releases/release-8/`. Its
`release.json` should contain:

```json
{
  "version": "release-8",
  "files": [
    { "path": "index.html", "version_id": "PINNED_S3_VERSION" },
    { "path": "assets/app.js", "version_id": "PINNED_S3_VERSION" }
  ]
}
```

Save `/releases/release-8` as the release version and provide `health_version`,
`manifest_version` and the manifest's SHA-256 as artifact fields. Enable S3
versioning. Seal that exact prefix with unconditional bucket-policy Deny rules
against Principal `*` for `s3:PutObject`, `s3:DeleteObject` and
`s3:DeleteObjectVersion`. Include the manifest itself under the seal. RevertGuard
checks every listed asset's current S3 version against the manifest, and checks
the pinned manifest hash. It does not grant itself bucket-policy write access.

The website adapter supports one registered S3 origin and the default cache
behavior. Recovery preserves the other distribution settings, uses `IfMatch`,
changes `OriginPath` and submits an invalidation with a deterministic caller
reference. Cache propagation is verified through version-bound HTTP checks.

## What happens on a failure

An EventBridge rule receives only the configured alarm or pipeline event, in the
reviewed account and region. The receiver validates the source and event time,
then commits a deduplication receipt, quota counter, incident and investigation
outbox job atomically. Delivery retries do not create duplicate investigations.
Each accepted investigation consumes the configured shared allowance; delivery
retries do not reset it.

The investigator reads the deployment, recent errors and approved recovery
procedure. A failed build with a healthy running release does not justify a
rollback. A proven regression can produce a five-minute proposal. The operator
approves it in RevertGuard; the executor rechecks ownership, project configuration,
expiry, versions, deployment revision and locks, then dispatches once.

Fresh health and business checks verify the resulting release. A lost AWS response
does not trigger a retry of the write. Authenticated read-only reconciliation can
verify the approved desired state later, while preserving the original uncertain
execution and audit events.

### Reading results after a pause

Open an incident from Dashboard history to review its recorded evidence and activity
after pausing a connection. A paused connection accepts no new investigations or
rollback decisions. Use **All dates** to find incidents outside the reporting period.

For HTTP health checks, an unfamiliar running release or an unsettled deployment
has unknown health. RevertGuard directs the investigation to review before proposing
a rollback. If a provider accepts a rollback and a verification read fails, the
executor retains the receipt and target lock. An authenticated read can verify the
approved release after the provider and checks are available. If website cache
invalidation was interrupted, an operator must inspect the distribution and cache
state before resolving the incident.
