# AWS services architecture

[The CDK stack](../../infra/stack.ts) assembles the sandbox and reviewed project bindings. Owner setup and account-specific parameters are documented in the [AWS setup guide](../AWS-MIGRATION.md).

| Service                       | Application responsibility                                                                                                               |
| ----------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| CloudFront and Amazon S3      | Serve the single-page app and redacted evidence from a private S3 origin. A separate runbook asset is read by the recovery path          |
| Amazon Cognito                | Managed sign-in, email verification, authenticator MFA, browser client, and the operators group                                          |
| API Gateway and AWS Lambda    | Same-origin HTTP API with a JWT authorizer, plus separate runtime functions for admission, dispatcher, investigator, executor, and tools |
| DynamoDB and DynamoDB Streams | State, owner index, transactional outbox, and a separate signup reservation ledger                                                       |
| Amazon SQS                    | Investigation and execution queues with failure isolation through dead-letter paths                                                      |
| Amazon EventBridge            | Configured failure signals and periodic lock observation                                                                                 |
| Amazon Bedrock and AgentCore  | Nova inference, managed harness, Gateway, and policy-scoped read tools                                                                   |
| Amazon CloudWatch and SNS     | Encrypted logs, alarms, and the existing recovery notification topic after subscription confirmation                                     |
| AWS KMS and AWS Backup        | Encryption and a separately managed backup option for the two state tables                                                               |
| AWS CDK and CloudFormation    | Reviewable assemblies and deployment change sets                                                                                         |

Connected targets provide their own application logs and health checks. Their adapter grants are scoped to the reviewed resources and deployment account and region.

[Failure signal wiring](../../infra/failure-signals.ts) · [Monitoring](monitoring-architecture.md) · [Backup design](disaster-recovery.md)
