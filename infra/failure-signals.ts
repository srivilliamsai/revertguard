import {
  CfnCondition,
  CfnParameter,
  CfnResource,
  CfnOutput,
  Fn,
  Duration,
  Stack,
  aws_cloudwatch as cloudwatch,
  aws_dynamodb as dynamodb,
  aws_iam as iam,
  aws_events as eventbridge,
  aws_events_targets as targets,
  aws_lambda as lambda,
  aws_logs as logs,
  aws_sqs as sqs,
} from 'aws-cdk-lib';

export interface FailureSignalPath {
  id: string;
  receiver: lambda.Function;
  deadLetterQueue: sqs.Queue;
  enabled?: CfnCondition;
}

export function grantFailureSignalState(
  receiver: lambda.Function,
  table: dynamodb.Table,
  projectKey?: string,
  releaseIds: string[] = [],
) {
  const prefix = projectKey ? `PROJECTDATA#${projectKey}#` : '';
  const readKeys = [
    `${prefix}INC#*`,
    `${prefix}SIGNAL#*`,
    ...(projectKey
      ? [`PROJECT#${projectKey}`, ...releaseIds.map((id) => `RELEASE#${projectKey}#${id}`)]
      : []),
  ];
  receiver.addToRolePolicy(
    new iam.PolicyStatement({
      actions: ['dynamodb:GetItem'],
      resources: [table.tableArn],
      conditions: { 'ForAllValues:StringLike': { 'dynamodb:LeadingKeys': readKeys } },
    }),
  );
  receiver.addToRolePolicy(
    new iam.PolicyStatement({
      actions: ['dynamodb:PutItem'],
      resources: [table.tableArn],
      conditions: {
        'ForAllValues:StringLike': {
          'dynamodb:LeadingKeys': [
            `${prefix}INC#*`,
            `${prefix}SIGNAL#*`,
            `${prefix}JOB#investigate#*`,
          ],
        },
      },
    }),
  );
  receiver.addToRolePolicy(
    new iam.PolicyStatement({
      actions: ['dynamodb:UpdateItem'],
      resources: [table.tableArn],
      conditions: { 'ForAllValues:StringEquals': { 'dynamodb:LeadingKeys': ['BUDGET#BUILD'] } },
    }),
  );
  if (projectKey)
    receiver.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['dynamodb:ConditionCheckItem'],
        resources: [table.tableArn],
        conditions: {
          'ForAllValues:StringEquals': { 'dynamodb:LeadingKeys': [`PROJECT#${projectKey}`] },
        },
      }),
    );
  table.encryptionKey?.grantEncryptDecrypt(receiver);
}

export function addCheckoutFailureSignals(
  stack: Stack,
  checkout: lambda.Function,
  receiver: lambda.Function,
) {
  const owner = new CfnParameter(stack, 'AutomaticIncidentOwner', {
    type: 'String',
    default: 'DISABLED',
    allowedPattern: 'DISABLED|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}',
    description:
      'Exact Cognito operator sub owning automatic checkout-dev investigations, or DISABLED.',
  });
  const enabled = new CfnCondition(stack, 'AutomaticInvestigationsEnabled', {
    expression: Fn.conditionNot(Fn.conditionEquals(owner.valueAsString, 'DISABLED')),
  });
  const existing = new Set(stack.node.findAll().filter((node) => node instanceof CfnResource));
  const applicationErrors = new logs.MetricFilter(stack, 'CheckoutApplicationErrors', {
    logGroup: checkout.logGroup,
    filterPattern: logs.FilterPattern.allTerms('ERROR'),
    metricNamespace: `${stack.stackName}/Checkout`,
    metricName: 'ApplicationErrors',
    metricValue: '1',
    defaultValue: 0,
  });
  const alarm = new cloudwatch.Alarm(stack, 'CheckoutErrors', {
    alarmName: `${stack.stackName}-checkout-dev-errors`,
    metric: new cloudwatch.MathExpression({
      expression: 'runtime + application',
      usingMetrics: {
        runtime: checkout.metricErrors({ period: Duration.minutes(1), statistic: 'Sum' }),
        application: applicationErrors.metric({ period: Duration.minutes(1), statistic: 'Sum' }),
      },
      period: Duration.minutes(1),
      label: 'Checkout runtime or logged application errors',
    }),
    threshold: 1,
    evaluationPeriods: 1,
    treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    alarmDescription:
      'Start an approval-gated checkout-dev investigation after runtime or logged application errors.',
  });
  alarm.node.addDependency(applicationErrors);
  const deadLetterQueue = new sqs.Queue(stack, 'FailureSignalDLQ', {
    encryption: sqs.QueueEncryption.SQS_MANAGED,
    retentionPeriod: Duration.days(14),
  });
  const rule = new eventbridge.Rule(stack, 'CheckoutFailureRule', {
    ruleName: `${stack.stackName}-checkout-failures`,
    eventPattern: {
      source: ['aws.cloudwatch'],
      detailType: ['CloudWatch Alarm State Change'],
      account: [stack.account],
      region: [stack.region],
      resources: [alarm.alarmArn],
      detail: { state: { value: ['ALARM'] } },
    },
    targets: [
      new targets.LambdaFunction(receiver, {
        deadLetterQueue,
        maxEventAge: Duration.minutes(15),
        retryAttempts: 2,
      }),
    ],
  });
  for (const node of stack.node.findAll()) {
    if (node instanceof CfnResource && !existing.has(node)) node.cfnOptions.condition = enabled;
  }
  receiver.addEnvironment('REVERTGUARD_FAILURE_OWNER', owner.valueAsString);
  receiver.addEnvironment(
    'REVERTGUARD_FAILURE_SOURCES',
    Fn.conditionIf(enabled.logicalId, Fn.toJsonString([alarm.alarmArn]), '[]').toString(),
  );
  new CfnOutput(stack, 'FailureAlarmArn', { value: alarm.alarmArn, condition: enabled });
  new CfnOutput(stack, 'FailureRuleArn', { value: rule.ruleArn, condition: enabled });
  return { id: 'Checkout', receiver, deadLetterQueue, enabled } satisfies FailureSignalPath;
}
