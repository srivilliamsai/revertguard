# Monitoring architecture

## Application failure detection

Each enabled binding names exact CloudWatch alarm or CodePipeline failure sources. EventBridge routes the configured resource events to a receiver. The receiver checks the bound source and event timing, and stores a deduplication receipt with the admitted work. The investigation still checks the current application before proposing recovery.

## RevertGuard operational signals

| Signal                                      | What it helps diagnose                                |
| ------------------------------------------- | ----------------------------------------------------- |
| Queue age or dead-letter messages           | Investigation or execution delivery problems          |
| DynamoDB stream iterator or outbox delivery | Delayed dispatch or messages that repeatedly fail     |
| Failure receiver or provider errors         | Missed admission, permissions, or runtime instability |
| Stale lock and missing lock samples         | Interrupted work and gaps in lock observation         |
| HTTP API 5xx or p95 latency                 | API errors or slow responses when traffic exists      |
| CloudFront 5xx                              | Errors visible at the public distribution             |

Alarms route to the configured recovery notification topic. Confirm the SNS subscription and verify delivery during setup. Access logging is an owner-controlled switch for the HTTP API. Its documented format includes request ID, route, status, and latencies.

The investigator logs bounded telemetry such as elapsed time, DynamoDB reads, and reported model usage. Use the [monitoring guide](../operations/monitoring-guide.md) to select the first check for each alarm.

[Alarm implementation](../../infra/recovery-monitoring.ts) · [Failure-event routing](../../infra/failure-signals.ts)
