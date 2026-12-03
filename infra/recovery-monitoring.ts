import {
  CfnCondition,
  CfnOutput,
  CfnParameter,
  Duration,
  Fn,
  type Stack,
  Token,
  aws_cloudwatch as cloudwatch,
  aws_dynamodb as dynamodb,
  aws_events as eventbridge,
  aws_events_targets as targets,
  aws_iam as iam,
  aws_kms as kms,
  aws_lambda as lambda,
  aws_logs as logs,
  aws_sqs as sqs,
} from 'aws-cdk-lib';
import type { FailureSignalPath } from './failure-signals';

interface WorkQueue {
  queue: sqs.Queue;
  deadLetterQueue: sqs.Queue;
}

interface MonitoringOptions {
  key: kms.Key;
  state: dynamodb.Table;
  lockKeys: string[];
  lockMonitor: lambda.Function;
  investigations: WorkQueue;
  executions: WorkQueue;
  outbox: lambda.Function;
  outboxFailures: sqs.Queue;
  signals: FailureSignalPath[];
  apiId: string;
  distributionId: string;
}

export function addRecoveryMonitoring(stack: Stack, options: MonitoringOptions) {
  const prefix = `${stack.stackName}-recovery`;
  const topicArn = stack.formatArn({ service: 'sns', resource: `${prefix}-alerts` });
  const delivery = new CfnParameter(stack, 'RecoveryAlertDelivery', {
    type: 'String',
    default: 'disabled',
    allowedValues: ['disabled', 'enabled'],
    description:
      'Enable after the owner creates the encrypted recovery topic and confirms its subscription.',
  });
  const deliveryEnabled = new CfnCondition(stack, 'RecoveryEmailEnabled', {
    expression: Fn.conditionEquals(delivery.valueAsString, 'enabled'),
  });
  const alarmActions = Token.asList(Fn.conditionIf(deliveryEnabled.logicalId, [topicArn], []));
  options.key.addToResourcePolicy(
    new iam.PolicyStatement({
      principals: [new iam.ServicePrincipal('cloudwatch.amazonaws.com')],
      actions: ['kms:Decrypt', 'kms:GenerateDataKey*'],
      resources: ['*'],
      conditions: {
        StringEquals: { 'kms:EncryptionContext:aws:sns:topicArn': topicArn },
      },
    }),
  );
  new CfnOutput(stack, 'RecoveryAlertsTopicArn', { value: topicArn, condition: deliveryEnabled });

  const notify = (id: string, props: cloudwatch.AlarmProps, enabled?: CfnCondition) => {
    const alarm = new cloudwatch.Alarm(stack, `Recovery${id}`, {
      alarmName: `${prefix}-${id}`,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
      ...props,
    });
    const resource = alarm.node.defaultChild as cloudwatch.CfnAlarm;
    resource.alarmActions = alarmActions;
    if (enabled) resource.cfnOptions.condition = enabled;
    return alarm;
  };
  const period = Duration.minutes(1);
  const maximum = { period, statistic: 'Maximum' };
  const apiMetric = (metricName: string, statistic: string) =>
    new cloudwatch.Metric({
      namespace: 'AWS/ApiGateway',
      metricName,
      dimensionsMap: { ApiId: options.apiId, Stage: '$default' },
      statistic,
      period,
    });
  notify('ApiServerErrors', {
    metric: apiMetric('5xx', 'Sum'),
    threshold: 3,
    evaluationPeriods: 1,
    alarmDescription:
      'Three or more HTTP API server errors in one minute. Check API and Lambda logs.',
  });
  notify('ApiLatency', {
    metric: apiMetric('Latency', 'p95'),
    threshold: 2_000,
    evaluationPeriods: 3,
    evaluateLowSampleCountPercentile: 'ignore',
    alarmDescription: 'HTTP API p95 latency is above two seconds for three minutes.',
  });
  notify('PublicServerErrorRate', {
    metric: new cloudwatch.Metric({
      namespace: 'AWS/CloudFront',
      metricName: '5xxErrorRate',
      dimensionsMap: { DistributionId: options.distributionId, Region: 'Global' },
      statistic: 'Average',
      period,
    }),
    threshold: 5,
    evaluationPeriods: 3,
    alarmDescription:
      'CloudFront server errors reach five percent for three minutes. Check public health and origin status.',
  });
  const deadLetters = (id: string, queue: sqs.Queue, enabled?: CfnCondition) =>
    notify(
      `${id}DeadLetters`,
      {
        metric: queue.metricApproximateNumberOfMessagesVisible(maximum),
        threshold: 1,
        evaluationPeriods: 1,
        alarmDescription: 'Review the failed delivery and recorded workflow state before redrive.',
      },
      enabled,
    );

  for (const [id, work, threshold] of [
    ['Investigation', options.investigations, 120],
    ['Execution', options.executions, 60],
  ] as const) {
    notify(`${id}QueueAge`, {
      metric: work.queue.metricApproximateAgeOfOldestMessage(maximum),
      threshold,
      evaluationPeriods: 1,
      alarmDescription: 'Queued workflow work is waiting longer than expected.',
    });
    deadLetters(id, work.deadLetterQueue);
  }
  notify('OutboxIteratorAge', {
    metric: options.outbox.metric('IteratorAge', maximum),
    threshold: 60_000,
    evaluationPeriods: 1,
    alarmDescription: 'The DynamoDB stream dispatcher is at least 60 seconds behind.',
  });
  deadLetters('Outbox', options.outboxFailures);

  for (const { id, receiver, deadLetterQueue, enabled } of options.signals) {
    deadLetters(`${id}Signal`, deadLetterQueue, enabled);
    notify(
      `${id}SignalAge`,
      {
        metric: receiver.metric('AsyncEventAge', maximum),
        threshold: 120_000,
        evaluationPeriods: 1,
        alarmDescription: 'Lambda failure-signal handling is at least 120 seconds behind.',
      },
      enabled,
    );
    notify(
      `${id}SignalDropped`,
      {
        metric: receiver.metric('AsyncEventsDropped', { period, statistic: 'Sum' }),
        threshold: 1,
        evaluationPeriods: 1,
        alarmDescription: 'Lambda dropped a failure signal after accepting delivery.',
      },
      enabled,
    );
  }

  const { lockMonitor, lockKeys, state } = options;
  lockMonitor.addEnvironment('REVERTGUARD_TABLE_NAME', state.tableName);
  lockMonitor.addEnvironment('REVERTGUARD_RECOVERY_LOCK_KEYS', JSON.stringify(lockKeys));
  lockMonitor.addToRolePolicy(
    new iam.PolicyStatement({
      actions: ['dynamodb:GetItem'],
      resources: [state.tableArn],
      conditions: {
        'ForAllValues:StringEquals': { 'dynamodb:LeadingKeys': lockKeys },
        Null: { 'dynamodb:LeadingKeys': 'false' },
      },
    }),
  );
  state.encryptionKey?.grantDecrypt(lockMonitor);
  const staleLocks = new logs.MetricFilter(stack, 'RecoveryLockSamples', {
    logGroup: lockMonitor.logGroup,
    filterPattern: logs.FilterPattern.exists('$.stale_recovery_locks'),
    metricNamespace: `${stack.stackName}/Recovery`,
    metricName: 'StaleRecoveryLocks',
    metricValue: '$.stale_recovery_locks',
  });
  new eventbridge.Rule(stack, 'RecoveryLockSchedule', {
    ruleName: `${prefix}-lock-monitor`,
    schedule: eventbridge.Schedule.rate(period),
    targets: [
      new targets.LambdaFunction(lockMonitor, {
        maxEventAge: Duration.minutes(2),
        retryAttempts: 1,
      }),
    ],
  }).node.addDependency(staleLocks);
  const metric = staleLocks.metric(maximum);
  notify('StaleLocks', {
    metric,
    threshold: 1,
    evaluationPeriods: 1,
    alarmDescription: 'An expired or legacy recovery lock is still present. Review its incident.',
  });
  notify('LockMonitorMissing', {
    metric,
    threshold: 0,
    comparisonOperator: cloudwatch.ComparisonOperator.LESS_THAN_THRESHOLD,
    evaluationPeriods: 3,
    treatMissingData: cloudwatch.TreatMissingData.BREACHING,
    alarmDescription:
      'The scheduled lock observer is missing samples. Check its schedule and logs.',
  });
}
