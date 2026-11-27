# Implementation and AWS transition

## Local stage

Implemented: responsive token-based UI, Python API, persistent local state, an explicit
simulation adapter, screened evidence fixtures, approval and execution controls,
health verification, replay and evaluation exports, and automated checks. The frontend
keeps the core recovery flow. The private dashboard adds reporting, and the public
evidence view contains static, redacted observations. Local drill controls remain
outside the product interface.

Local mode deliberately uses no cloud adapter. The separate AWS implementation was
deployed and completed a real checkout-dev recovery on November 23, using the native
managed harness and authenticated approval. See [AWS implementation and setup](AWS-MIGRATION.md)
and the current [connected-project delivery record](DELIVERY-2026-11-26.md).

## AWS release gates

1. Verified for the existing checkout-dev deployment: configured deployment identity,
   us-east-1 model access and reviewed infrastructure. New deployment changes still
   require review; owner IAM updates remain manual.
2. Implemented: CDK for S3/CloudFront, Cognito, API Gateway/Lambda, SQS, DynamoDB, Gateway,
   Guardrails and the native managed harness resource.
3. Implemented: Cognito authorization; local login and drills are absent from the cloud API.
4. Implemented: separate DynamoDB and Lambda deployment adapters with conditional writes.
5. Implemented: managed harness investigator adapter with three read tools:
   get_deployment, get_recent_errors and get_runbook. Strictly validate its recommendation.
6. Verified for checkout-dev: proposals bind actual version identifiers and Alias RevisionId;
   one authenticated approval produced one successful rollback from version 9 to 8.
   Connected-project transaction, duplicate-delivery and uncertain-result tests also run
   locally; their new live acceptance is tracked separately.
7. Implemented: developer-only tooling to seed healthy/failing sandbox versions. Never expose
   setup/reset capabilities to the agent or public viewers.
8. Deployed: Bedrock Guardrails at model boundaries and screening of tool results before
   they enter model context. Identity and authorization remain deterministic.
9. Verified on November 26: a real CloudWatch alarm created an investigation, the native
   harness proposed version 9 to 8, and the operator's authenticated approval produced
   a verified recovery. All three independent AWS health checks passed; the expired
   first attempt remained unexecuted. See the delivery record for exact evidence.
   Other application resources were not supplied, so ECS, CodeDeploy and static-site
   adapters have local and SDK-contract evidence rather than live application acceptance.

Initial harness budget: maxIterations 5, timeout 90 seconds, maxTokens 2,000 output tokens,
per-model output cap 800, idle timeout 60 seconds, maximum lifetime five minutes,
fresh session per incident and no long-term memory. Deny caller configuration overrides.

## Budget

The deployment started with a ten-investigation lifetime allowance. The approved
November 27 release raised it to eleven without resetting the counter. The five
adversarial screening tests used the remaining allowance; eleven are now used.
Further live investigations require a new budget decision. Reported harness tokens
are partial usage observations, not a complete bill; Guardrails and other AWS services
have separate consumption. Static evidence visitors cannot invoke the agent. Avoid EC2, NAT,
OpenSearch and continuous model-based evaluation. Budget alerts are at $20/$30/$36;
alerts may be delayed and do not enforce an absolute spending ceiling.

## CI and handoff

CI runs local unit/API/browser tests and builds without AWS credentials. Manual cloud
deployment comes only after the local release passes and the user starts the AWS stage.
The local checks and reviewed dashboard update passed on November 27. Five actual
deployed adversarial prompts, including injection, are recorded with their enforcement
layer and unchanged alias. The rules, architecture, article draft and running
screenshots are prepared. The entrant chose MIT source publication; the competition
accepts a repository or demo link and does not require a particular source license.
The owner approved MIT source publication on November 27. Originality, eligibility
confirmation and the final Builder Center submission remain owner actions. See the
dashboard release record and the repository's Actions page for hosted CI status.
