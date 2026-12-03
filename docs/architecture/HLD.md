# High-level design

RevertGuard investigates a failed deployment, proposes a specific healthy release, and verifies recovery after an operator approves it. Each project binds one development or staging deployment unit and its health checks.

## Actors and boundaries

| Actor                | Responsibility                                                                                                     |
| -------------------- | ------------------------------------------------------------------------------------------------------------------ |
| Application pipeline | Publishes immutable releases and emits configured failure signals                                                  |
| Workspace operator   | Registers a project, starts an investigation, inspects evidence, and decides whether to approve the exact proposal |
| AWS owner            | Reviews IAM and connection plans, activates bindings, and manages account controls                                 |
| Investigation worker | Collects evidence and turns an eligible recommendation into a time-limited proposal                                |
| Rollback executor    | Claims the approved action, checks the current revision, and verifies the deployment after dispatch                |
| Public visitor       | Reads redacted examples on the Evidence page                                                                       |

## Recovery scope

| Deployment unit                      | Saved healthy release                                |
| ------------------------------------ | ---------------------------------------------------- |
| Lambda function alias                | Numeric published function version                   |
| ECS rolling service                  | Task definition with digest-pinned container images  |
| EC2 application through CodeDeploy   | Versioned S3 bundle for an in-place deployment group |
| CloudFront website with an S3 origin | Sealed release prefix and pinned manifest            |

A website, its API, and a database schema change have different recovery boundaries. Register the website and API separately. Coordinate schema changes and multi-service releases through the application's own release process.

The local simulator uses SQLite, deterministic evidence, and a test deployment. Cloud mode uses the managed AgentCore harness and AWS adapters. The public [Evidence page](https://d2djp5uky1a2hf.cloudfront.net/proof) identifies the recorded Lambda recovery and labels simulation evidence separately.

[System diagrams](system-architecture.md) · [Platform requirements](../CONNECTING-PROJECTS.md)
