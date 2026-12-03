# System architecture

## AWS development deployment

```mermaid
flowchart LR
  accTitle: RevertGuard AWS service boundaries
  accDescr: CloudFront serves public and private app routes. Authenticated API writes queue work through DynamoDB. Read-only investigation and approved execution use separate workers.
  Browser["Browser"] --> CDN["CloudFront"]
  CDN --> Web["Private S3 frontend"]
  Browser --> Login["Cognito managed login"]
  CDN --> Gateway["HTTP API with JWT authorizer"]
  Gateway --> API["API Lambda"]
  Signal["Bounded EventBridge failure signal"] --> Receiver["Failure receiver"]
  API --> State["DynamoDB State"]
  Receiver --> State
  State --> Outbox["Stream and outbox dispatcher"]
  Outbox --> IQ["Investigation queue"]
  Outbox --> EQ["Execution queue"]
  IQ --> Investigator["Investigation worker"]
  Investigator --> Harness["AgentCore and read tools"]
  Investigator --> State
  EQ --> Executor["Restricted executor"]
  Executor --> Target["Registered deployment"]
  Executor --> State
```

The workflow starts through a configured failure signal or an authenticated report. The API keeps decisions owner-scoped. The dispatcher sends recorded jobs to the appropriate queue. The browser reads an incident and its audit trail from the API.

## Local simulator

```mermaid
flowchart LR
  accTitle: RevertGuard local simulator
  accDescr: Vite proxies the browser to FastAPI, which uses a local session, SQLite, a deterministic investigator, and a test checkout service.
  Browser["React browser app"] --> Vite["Vite API proxy"]
  Vite --> API["FastAPI local app"]
  API --> SQLite["SQLite"]
  API --> Investigator["Deterministic investigator"]
  API --> Executor["Local recovery executor"]
  Executor --> Fixture["Simulated deployment and health checks"]
  Executor --> SQLite
```

The simulator exercises the workflow using local state. Use the [live validation guide](../testing/aws-live-validation.md) to establish AWS-specific behavior and permissions.

[Service roles](aws-services-architecture.md) · [Sequence diagram](sequence-diagram.md)
