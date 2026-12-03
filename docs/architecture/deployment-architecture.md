# Deployment architecture

## RevertGuard application release

```mermaid
flowchart LR
  accTitle: Promotion of a verified RevertGuard release
  accDescr: GitHub CI builds and attests a package. A reviewed CloudFormation change set applies it. Read-back verifies that the live release matches the package.
  Source["Reviewed commit"] --> CI["GitHub functional, browser, dependency, and CodeQL checks"]
  CI --> Package["Attested frontend and ARM64 backend package"]
  Package --> Synth["Account-bound CDK synthesis"]
  Synth --> Plan["Reviewed CloudFormation change set"]
  Plan --> Dev["Existing development stack"]
  Dev --> Readback["Live template, package hashes, and public health"]
```

Deployment starts with a package tied to one commit and CI run. The change-set guard checks the approved assembly, parameters, conditional changes, and replacement risk. Read-back compares the public frontend files and Lambda package hashes with the attested manifest. The website and API expose release markers used by that verification.

## Connected application release

The application pipeline publishes its own artifacts. A reviewed binding maps its service, pinned release, failure sources, and health checks to the project. The approved rollback restores the application's saved version while a RevertGuard application restore republishes a previously verified RevertGuard package.

ECS and CodeDeploy deployments coordinate their writers through the [shared deployment guard](../CONNECTING-PROJECTS.md#ecs-and-codedeploy-ci-guard). Connection activation uses the precise account-bound manifests and policies generated during review.

[Deployment guide](../operations/deployment-guide.md) · [Attested release procedure](../RELEASE.md)
