# Architecture guide

RevertGuard connects deployment evidence to an exact, operator-approved recovery.
This guide covers the local simulator and the AWS development deployment.

| Start here                                            | Covers                                                           |
| ----------------------------------------------------- | ---------------------------------------------------------------- |
| [High-level design](HLD.md)                           | Actors, system boundaries, and supported deployment units        |
| [Low-level design](LLD.md)                            | Modules, persistence ports, and transaction boundaries           |
| [System architecture](system-architecture.md)         | Component diagrams for cloud and local modes                     |
| [AI architecture](ai-architecture.md)                 | AgentCore, Nova, read tools, and Guardrails                      |
| [AWS services](aws-services-architecture.md)          | AWS services and the roles they play                             |
| [Data model](database-erd.md)                         | Logical relationships, DynamoDB item families, and local storage |
| [Sequence diagram](sequence-diagram.md)               | A failure signal through a verified recovery                     |
| [Data flow](data-flow.md)                             | Evidence, credentials, private state, and public output          |
| [Use cases](use-case.md)                              | Operator, owner, and visitor workflows                           |
| [State machine](state-machine.md)                     | Incident transitions and interrupted work                        |
| [Security architecture](security-architecture.md)     | Trust boundaries and independent enforcement                     |
| [Deployment architecture](deployment-architecture.md) | RevertGuard releases and connected deployment bindings           |
| [Rollback workflow](rollback-workflow.md)             | Provider-specific dispatch and verification                      |
| [Approval workflow](approval-workflow.md)             | Immutable proposals, operator decisions, and single-use claims   |
| [Monitoring architecture](monitoring-architecture.md) | Failure signals, workflow alarms, and operational telemetry      |
| [Disaster recovery](disaster-recovery.md)             | Data protection and isolated restore design                      |

[API guide](../api/README.md) · [User manual](../USER-MANUAL.md)
