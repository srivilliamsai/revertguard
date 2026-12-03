# Development releases

GitHub Actions builds the frontend and Lambda ZIP once. The Linux ARM64 runner imports
the actual packaged Lambda and its native dependencies. CDK synthesizes with those
files and Playwright production preview consumes the bundled frontend. After the
functional checks and dependency audits pass, the trusted push workflow attests the
bundle. Deployment also requires all three CodeQL checks to pass on its exact SHA.
[Artifact attestations](https://docs.github.com/en/actions/security-for-github-actions/using-artifact-attestations/using-artifact-attestations-to-establish-provenance-for-builds)

Use the restricted `revertguard-deploy` profile and the offline-prepared account
manifest for the existing `RevertGuardDev` stack in `us-east-1`. Release synthesis
starts from the approved Git commit and the signed ZIP. Use a checkout containing that
commit, Node 24, Python 3.14, uv, and a GitHub CLI that supports artifact attestation
verification. Install the local CLI dependencies with `uv sync --frozen --extra cloud`.
Renew the AWS source login privately as needed.

## Build evidence and review

1. Select the reviewed full commit SHA, its successful `Local verification` push
   run ID, and `refs/heads/main` or the reviewed `refs/heads/release/...` ref. Confirm
   the GitHub CodeQL and supply-chain results for that revision. Download its
   `revertguard-release-<SHA>-<attempt>` artifact to a private directory. The archive
   contains `release.zip`. The Actions candidate bundle is an intermediate artifact.
2. Run `synth`. Provide the current private connection plans when existing projects
   are configured. This step uses GitHub for provenance and synthesizes without
   an AWS session. It creates a private directory containing the reviewed account's
   template, assembly, exact release ZIP, and synthesis record.

   ```sh
   npm run cloud:deploy -- synth \
     --bundle /path/to/release.zip --revision FULL_SHA --run-id RUN_ID \
     --ref refs/heads/main
   ```

3. Review the actual `assembly/RevertGuardDev.template.json` and the local synthesis
   digest. Check stack account, region, connection bindings, scoped permissions,
   parameters, data protection, and any service that will incur new charges. After
   this review, prepare the change set. Preparation publishes the exact assets to the
   existing CDK staging bucket and creates a CloudFormation preview.

   ```sh
   npm run cloud:deploy -- prepare --profile revertguard-deploy \
     --stage /path/to/release-directory --approve-synth REVIEWED_SYNTHESIS_DIGEST
   ```

4. Review the named change set in CloudFormation and its private `change-set.json`.
   The wrapper requires in-place changes and protects the budget, tables, user pool,
   keys, and buckets. It records conditional changes for identical Lambda permissions
   that reference in-place resources, and for a website deployment that only changes
   its source asset while retaining existing objects. Old Lambda or Guardrail versions
   can leave the stack when the live template retains them. Execute the concrete plan
   after approval. The wrapper rechecks the baseline, plan, and template before using
   the exact change set ID.

   ```sh
   npm run cloud:deploy -- execute --profile revertguard-deploy \
     --stage /path/to/release-directory --approve-plan REVIEWED_CHANGE_SET_DIGEST
   ```

## Verify a release

After CloudFormation reports `UPDATE_COMPLETE`, run the read-only verifier.

```sh
npm run cloud:deploy -- verify --profile revertguard-deploy \
  --stage /path/to/release-directory
```

The verifier compares the live template to the approved assembly. It checks the deployed
Python Lambdas' `CodeSha256` against the signed ARM64 ZIP, the asset digests of the live
frontend, the cloud configuration's Cognito client, and the API and frontend revision
markers. The verification record includes the exact bundle digest and checked resources.
It covers artifact and public health checks. For app acceptance, sign in privately as an
existing operator and open Dashboard and a previously authorized incident link. Record
whether the expected data loads and whether a signed-out session is denied private data.
If AgentCore logging needs configuration and that work is approved, run
`npm run cloud:deploy -- finish-logging --profile revertguard-deploy`.

If submission or verification fails, inspect the CloudFormation Events tab before
retrying. `EXECUTION_REQUESTED` records an attempted submission. CloudFormation can
roll back a failed update. Verify the actual stack revision and public health before
moving on. A repeat of `verify` makes read-only checks if asset propagation delayed
one of the first probes. The shared dev URL can begin serving during an in-place
update. Separate staging traffic and a canary gate require their own environment
before a production rollout.

## Restore an application release

Archive the active and previous successfully verified release directories and retain
their Git commits. Before declaring a release known good, record the signed-in checks
and any separately authorized application workflow checks. A CloudFormation rollback
or a RevertGuard incident rollback has its own scope. An application restore republishes
the previously reviewed application artifact and parameter value to the dev stack.

Pass the earlier bundle, CI run, SHA, ref, and `--restore /path/to/earlier-release` to
`synth`. Supply current connection plans and repeat the same `prepare`, approval,
`execute`, and verification sequence. The restore must pass the same cloud change-set
guards and artifact checks. A restore that would remove or replace protected resources
requires a separately reviewed compatible build or workload recovery plan. Review data
compatibility before restoring earlier code. For the first attested deployment, a
previous attested restore point is available only after a second verified release.

## Inventory retired frontend assets

Store the current and previous verified bundles securely outside Git. Keep the archived
release inputs and evidence for at least 30 days, and retain the previous known-good
release beyond that period while it is the supported restore point. GitHub retains the
attested download for 30 days. Archive it before expiration.

In the owner console, identify the exact website bucket for `RevertGuardDev` and confirm
the running revision. Export its object list and modification timestamps using an
authorized read-only S3 inventory or `list-objects-v2` query for that bucket as a
private JSON file with a `Contents` array. Inspect candidates from both verified
release manifests and the 30-day minimum age window.

```sh
npm run cloud:deploy -- inventory --current /path/to/active-release \
  --previous /path/to/rollback-release --objects /path/to/website-object-list.json
```

The inventory also protects assets in locally archived releases verified within the
past 30 days. Review candidates against any additional retained releases and open release windows.
The output is an inventory for owner review. Confirm the exact bucket, keys, cache
lifetime, and restore point before authorizing a separate deletion. Keep `index.html`,
`config.json`, evidence files, and the packaged release marker as required by the site.
[CloudFront content expiration](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Expiration.html)
