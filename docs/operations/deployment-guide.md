# Deployment guide

Use [AWS setup and deployment](../AWS-MIGRATION.md) for account preparation and [verified releases](../RELEASE.md) for the artifact workflow.

| Phase    | Operator action                                                                                        |
| -------- | ------------------------------------------------------------------------------------------------------ |
| Prepare  | Review owner IAM setup, the deployment region, budgets, and operator access                            |
| Validate | Run local checks, cloud conformance, and both browser suites                                           |
| Assemble | Select the attested package for the reviewed commit and prepare the exact account-bound CDK assembly   |
| Review   | Inspect the CloudFormation change set, permissions, replacement flags, and protected resources         |
| Apply    | Execute the reviewed change set with the configured deployment identity                                |
| Confirm  | Wait for the stack update, verify the live artifact, and do the approved application acceptance checks |

The development release path uses a restricted deployment identity. Keep the review and verification records with the private CI artifact archive. Use the verified prior release procedure when restoring RevertGuard itself.

## Activate a connected deployment

Use the application's own pipeline to publish an immutable version. In Projects, register the connection, save the release, and download the setup plan. The AWS owner reviews and deploys the connection binding, and an operator verifies its healthy release. The application's rollback workflow then targets that registered resource and provider revision.

[Connection requirements](../CONNECTING-PROJECTS.md) · [Deployment architecture](../architecture/deployment-architecture.md) · [Live acceptance](../testing/aws-live-validation.md)
