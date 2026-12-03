import { App } from 'aws-cdk-lib';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { describe, expect, it } from 'vitest';
import { RevertGuardStack } from './stack';

const stack = new RevertGuardStack(new App(), 'TestRevertGuard', {
  env: { account: '123456789012', region: 'us-east-1' },
});
const template = Template.fromStack(stack);
const json = template.toJSON();
const entries = (type: string) => Object.entries(template.findResources(type));
const statements = (role: string) =>
  entries('AWS::IAM::Policy')
    .filter(([, value]) =>
      value.Properties.Roles?.some((r: { Ref?: string }) => r.Ref?.startsWith(role)),
    )
    .flatMap(([, value]) => value.Properties.PolicyDocument.Statement);

describe('AWS infrastructure boundaries', () => {
  it('isolates decisions, execution claims and the emergency control record', () => {
    const stateArn = { 'Fn::GetAtt': ['State1C20CC9A', 'Arn'] };
    const stateStatements = (role: string, action: string) =>
      statements(role).filter(
        (row) =>
          [row.Action].flat().includes(`dynamodb:${action}`) &&
          [row.Resource]
            .flat()
            .some((resource) => JSON.stringify(resource) === JSON.stringify(stateArn)),
      );
    const allowed = (role: string, action: string) =>
      stateStatements(role, action).flatMap(
        (row) => row.Condition['ForAllValues:StringLike']['dynamodb:LeadingKeys'],
      );
    const investigator = 'InvestigatorServiceRole';
    const executor = 'ExecutorServiceRole';
    const api = 'ApiServiceRole';
    expect(allowed(investigator, 'GetItem')).toEqual(['INC#*', 'CONTROL#RECOVERY']);
    expect(allowed(investigator, 'PutItem')).toEqual(['INC#*']);
    expect(allowed(investigator, 'DeleteItem')).toEqual([]);
    expect(allowed(executor, 'PutItem')).toEqual(['INC#*', 'CLAIM#*']);
    expect(allowed(executor, 'ConditionCheckItem')).toEqual(['CONTROL#RECOVERY', 'DECISION#*']);
    expect(allowed(executor, 'DeleteItem')).toEqual(['LOCK#checkout-dev']);
    expect(allowed(api, 'GetItem')).toContain('CLAIM#*');
    expect(allowed(api, 'PutItem')).toContain('DECISION#*');
    expect(allowed(api, 'PutItem')).not.toContain('CLAIM#*');
    for (const role of [api, investigator, executor, 'FailureReceiverServiceRole']) {
      const items = [
        'GetItem',
        'PutItem',
        'UpdateItem',
        'DeleteItem',
        'BatchGetItem',
        'ConditionCheckItem',
      ];
      for (const action of items) {
        for (const statement of stateStatements(role, action)) {
          expect(statement.Condition.Null['dynamodb:LeadingKeys']).toBe('false');
        }
      }
      expect(stateStatements(role, 'Scan')).toEqual([]);
      expect(stateStatements(role, 'BatchWriteItem')).toEqual([]);
      for (const action of ['PutItem', 'UpdateItem', 'DeleteItem']) {
        expect(allowed(role, action)).not.toContain('CONTROL#RECOVERY');
      }
    }
    const query = stateStatements(api, 'Query');
    expect(query).toHaveLength(1);
    expect(query[0].Condition).toMatchObject({
      'ForAllValues:StringEquals': { 'dynamodb:Attributes': ['pk', 'owner', 'created'] },
      StringEquals: { 'dynamodb:Select': 'SPECIFIC_ATTRIBUTES' },
      Null: { 'dynamodb:Attributes': 'false' },
    });
    expect(JSON.stringify(query[0].Resource)).toContain('/index/ByOwner');
    expect(stateStatements(investigator, 'Query')).toEqual([]);
    expect(stateStatements(executor, 'Query')).toEqual([]);
  });

  it('installs service alarms and supports redacted API access logs with approved permissions', () => {
    const [, stage] = entries('AWS::ApiGatewayV2::Stage')[0];
    expect(stage.Properties.DefaultRouteSettings).toEqual({
      ThrottlingBurstLimit: 20,
      ThrottlingRateLimit: 10,
    });
    const [condition, logSettings, disabled] = stage.Properties.AccessLogSettings['Fn::If'];
    expect(condition).toBe('ApiAccessLogsEnabled');
    expect(disabled).toEqual({ Ref: 'AWS::NoValue' });
    expect(json.Parameters.ApiAccessLogging.Default).toBe('disabled');
    expect(JSON.parse(logSettings.Format)).toEqual({
      requestId: '$context.requestId',
      route: '$context.routeKey',
      status: '$context.status',
      responseLatencyMs: '$context.responseLatency',
      integrationLatencyMs: '$context.integrationLatency',
    });
    template.hasResourceProperties('AWS::Logs::LogGroup', {
      LogGroupName: 'TestRevertGuard-ApiAccess',
      RetentionInDays: 14,
      KmsKeyId: Match.anyValue(),
    });
    template.hasResourceProperties('AWS::CloudWatch::Alarm', {
      AlarmName: 'TestRevertGuard-recovery-ApiServerErrors',
      Namespace: 'AWS/ApiGateway',
      MetricName: '5xx',
      Dimensions: [
        { Name: 'ApiId', Value: { Ref: 'ApprovedHttpApiId' } },
        { Name: 'Stage', Value: '$default' },
      ],
      Threshold: 3,
      AlarmActions: Match.anyValue(),
    });
    template.hasResourceProperties('AWS::CloudWatch::Alarm', {
      AlarmName: 'TestRevertGuard-recovery-ApiLatency',
      MetricName: 'Latency',
      ExtendedStatistic: 'p95',
      EvaluateLowSampleCountPercentile: 'ignore',
      Threshold: 2000,
    });
    template.hasResourceProperties('AWS::CloudWatch::Alarm', {
      AlarmName: 'TestRevertGuard-recovery-PublicServerErrorRate',
      Namespace: 'AWS/CloudFront',
      MetricName: '5xxErrorRate',
      Dimensions: Match.arrayWith([{ Name: 'Region', Value: 'Global' }]),
    });
  });

  it('keeps default sign-in and supports an approved TLS 1.2+ hostname and release proof', () => {
    const [, row] = entries('AWS::CloudFront::Distribution')[0];
    const distribution = row.Properties.DistributionConfig;
    expect(distribution.ViewerCertificate['Fn::If']).toEqual([
      'CustomWebsiteViewer',
      {
        AcmCertificateArn: { Ref: 'ViewerCertificateArn' },
        MinimumProtocolVersion: 'TLSv1.2_2025',
        SslSupportMethod: 'sni-only',
      },
      { Ref: 'AWS::NoValue' },
    ]);
    expect(distribution.Aliases['Fn::If'][1]).toEqual([{ Ref: 'WebsiteHostname' }]);
    expect(json.Rules.ViewerCertificatePair.Assertions).toHaveLength(1);
    expect(json.Parameters.WebsiteHostname.Default).toBe('');
    expect(json.Parameters.ViewerCertificateArn.Default).toBe('');
    expect(distribution.CacheBehaviors).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          PathPattern: '/release.json',
          ViewerProtocolPolicy: 'https-only',
          CachePolicyId: '4135ea2d-6df8-44a3-9df3-4b5a84be39ad',
        }),
      ]),
    );
    const [, client] = entries('AWS::Cognito::UserPoolClient')[0];
    expect(JSON.stringify(client.Properties.CallbackURLs[0])).toContain('DomainName');
    expect(client.Properties.CallbackURLs[1]['Fn::If'][0]).toBe('CustomWebsiteViewer');
    expect(client.Properties.LogoutURLs[1]['Fn::If'][0]).toBe('CustomWebsiteViewer');
    expect(json.Parameters.ArtifactRevision.Default).toBe('unverified');
    expect(json.Outputs.ReleaseRevision.Value).toEqual({ Ref: 'ArtifactRevision' });
    template.hasResourceProperties('AWS::Lambda::Function', {
      Handler: 'revertguard.cloud.handlers.api_handler',
      Environment: {
        Variables: Match.objectLike({ REVERTGUARD_RELEASE_REVISION: { Ref: 'ArtifactRevision' } }),
      },
    });
  });

  it('keeps automatic investigations inactive until an exact owner is configured', () => {
    expect(json.Parameters.AutomaticIncidentOwner.Default).toBe('DISABLED');
    for (const id of ['CheckoutFailureRule', 'CheckoutErrors', 'FailureSignalDLQ']) {
      const [, row] = Object.entries<any>(json.Resources).find(([key]) => key.startsWith(id))!;
      expect(row.Condition).toBe('AutomaticInvestigationsEnabled');
    }
    expect(json.Outputs.FailureAlarmArn.Condition).toBe('AutomaticInvestigationsEnabled');
    const receiver = entries('AWS::Lambda::Function').find(([key]) =>
      key.startsWith('FailureReceiver'),
    )![1];
    const env = JSON.stringify(receiver.Properties.Environment.Variables);
    expect(env).toContain('AutomaticIncidentOwner');
    expect(env).toContain('AutomaticInvestigationsEnabled');
    const receiverActions = statements('FailureReceiver').flatMap((row) =>
      Array.isArray(row.Action) ? row.Action : [row.Action],
    );
    expect(receiverActions).not.toContain('lambda:UpdateAlias');
    expect(receiverActions).not.toContain('bedrock-agentcore:InvokeHarness');
    expect(receiverActions).not.toContain('dynamodb:Scan');
    expect(receiverActions).not.toContain('dynamodb:Query');
    expect(receiverActions).not.toContain('dynamodb:DeleteItem');
    const receiverPolicy = JSON.stringify(statements('FailureReceiver'));
    expect(receiverPolicy).toContain('JOB#investigate#*');
    expect(receiverPolicy).not.toContain('JOB#execute');
    expect(receiverPolicy).not.toContain('DECISION#');
  });
  it('requires the runtime boundary and IAM path on every generated role', () => {
    const roles = entries('AWS::IAM::Role');
    expect(roles.length).toBeGreaterThan(5);
    for (const [, role] of roles) {
      expect(role.Properties.Path).toBe('/revertguard/runtime/');
      expect(role.Properties.PermissionsBoundary).toEqual({
        'Fn::Join': [
          '',
          [
            'arn:',
            { Ref: 'AWS::Partition' },
            ':iam::123456789012:policy/RevertGuardRuntimeBoundary',
          ],
        ],
      });
    }
  });
  it('detects handled application errors as well as Lambda runtime failures', () => {
    template.hasResourceProperties('AWS::Logs::MetricFilter', {
      FilterPattern: '"ERROR"',
      MetricTransformations: [
        {
          DefaultValue: 0,
          MetricName: 'ApplicationErrors',
          MetricNamespace: 'TestRevertGuard/Checkout',
          MetricValue: '1',
        },
      ],
    });
    const filter = entries('AWS::Logs::MetricFilter').find(([key]) =>
      key.startsWith('CheckoutApplicationErrors'),
    )![1];
    expect(filter.Condition).toBe('AutomaticInvestigationsEnabled');
    const alarm = entries('AWS::CloudWatch::Alarm').find(([key]) =>
      key.startsWith('CheckoutErrors'),
    )![1].Properties;
    expect(alarm.Metrics).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ Expression: 'runtime + application' }),
        expect.objectContaining({
          Id: 'runtime',
          MetricStat: expect.objectContaining({
            Metric: expect.objectContaining({ MetricName: 'Errors', Namespace: 'AWS/Lambda' }),
          }),
        }),
        expect.objectContaining({
          Id: 'application',
          MetricStat: expect.objectContaining({
            Metric: { MetricName: 'ApplicationErrors', Namespace: 'TestRevertGuard/Checkout' },
          }),
        }),
      ]),
    );
  });
  it('keeps the encrypted SNS topic and its email subscription in the owner template', () => {
    const owner = JSON.parse(
      readFileSync(new URL('./recovery-notifications.template.json', import.meta.url), 'utf8'),
    );
    expect(
      Object.values<any>(owner.Resources)
        .map((row) => row.Type)
        .sort(),
    ).toEqual(['AWS::SNS::Subscription', 'AWS::SNS::Topic', 'AWS::SNS::TopicPolicy']);
    expect(owner.Resources.RecoveryAlertTopic.Properties).toMatchObject({
      TopicName: 'RevertGuardDev-recovery-alerts',
      KmsMasterKeyId: { Ref: 'EncryptionKeyArn' },
    });
    expect(owner.Resources.RecoveryAlertEmail.Properties).toEqual({
      Protocol: 'email',
      Endpoint: { Ref: 'AlertEmail' },
      TopicArn: { Ref: 'RecoveryAlertTopic' },
    });
    const policy = owner.Resources.RecoveryAlertTopicPolicy.Properties.PolicyDocument;
    expect(policy.Id).toEqual({ 'Fn::Sub': '${AWS::StackName}-RecoveryAlertTopicPolicy' });
    expect(policy.Statement).toEqual([
      {
        Sid: 'AllowRecoveryAlarmPublish',
        Effect: 'Allow',
        Action: 'sns:Publish',
        Principal: { Service: 'cloudwatch.amazonaws.com' },
        Resource: { Ref: 'RecoveryAlertTopic' },
        Condition: {
          ArnLike: {
            'aws:SourceArn': {
              'Fn::Sub':
                'arn:${AWS::Partition}:cloudwatch:${AWS::Region}:${AWS::AccountId}:alarm:RevertGuardDev-recovery-*',
            },
          },
          StringEquals: { 'aws:SourceAccount': { Ref: 'AWS::AccountId' } },
        },
      },
      {
        Sid: 'DenyInsecurePublish',
        Effect: 'Deny',
        Principal: '*',
        Action: 'sns:Publish',
        Resource: { Ref: 'RecoveryAlertTopic' },
        Condition: { Bool: { 'aws:SecureTransport': 'false' } },
      },
    ]);
    template.resourceCountIs('AWS::SNS::Topic', 0);
    template.resourceCountIs('AWS::SNS::Subscription', 0);
    expect(JSON.stringify(entries('AWS::KMS::Key'))).toContain('TestRevertGuard-recovery-alerts');
  });
  it('routes workflow age and failed deliveries to the exact owner topic when enabled', () => {
    expect(json.Parameters.RecoveryAlertDelivery.Default).toBe('disabled');
    expect(json.Conditions.RecoveryEmailEnabled).toEqual({
      'Fn::Equals': [{ Ref: 'RecoveryAlertDelivery' }, 'enabled'],
    });
    const topicArn = json.Outputs.RecoveryAlertsTopicArn.Value;
    expect(JSON.stringify(topicArn)).toContain(
      ':sns:us-east-1:123456789012:TestRevertGuard-recovery-alerts',
    );
    const expectations = [
      ['InvestigationQueueAge', 'AWS/SQS', 'ApproximateAgeOfOldestMessage', 120, 'Investigations'],
      ['ExecutionQueueAge', 'AWS/SQS', 'ApproximateAgeOfOldestMessage', 60, 'Executions'],
      ['OutboxIteratorAge', 'AWS/Lambda', 'IteratorAge', 60_000, 'Outbox'],
      ['CheckoutSignalAge', 'AWS/Lambda', 'AsyncEventAge', 120_000, 'FailureReceiver'],
      ['CheckoutSignalDropped', 'AWS/Lambda', 'AsyncEventsDropped', 1, 'FailureReceiver'],
      ...[
        ['Investigation', 'InvestigationsDLQ'],
        ['Execution', 'ExecutionsDLQ'],
        ['Outbox', 'OutboxFailures'],
        ['CheckoutSignal', 'FailureSignalDLQ'],
      ].map(([name, source]) => [
        `${name}DeadLetters`,
        'AWS/SQS',
        'ApproximateNumberOfMessagesVisible',
        1,
        source,
      ]),
    ] as const;
    for (const [id, namespace, metric, threshold, source] of expectations) {
      const [, row] = entries('AWS::CloudWatch::Alarm').find(
        ([, row]) => row.Properties.AlarmName === `TestRevertGuard-recovery-${id}`,
      )!;
      expect(row.Properties).toMatchObject({
        Namespace: namespace,
        MetricName: metric,
        Period: 60,
        Threshold: threshold,
        EvaluationPeriods: 1,
        TreatMissingData: 'notBreaching',
        AlarmActions: { 'Fn::If': ['RecoveryEmailEnabled', [topicArn], []] },
      });
      expect(JSON.stringify(row.Properties.Dimensions)).toContain(source);
      expect(row.Condition).toBe(
        id.toString().startsWith('CheckoutSignal') ? 'AutomaticInvestigationsEnabled' : undefined,
      );
    }
  });
  it('schedules lock sampling with exact read-only access and monitors missing samples', () => {
    const [id, fn] = entries('AWS::Lambda::Function').find(([key]) =>
      key.startsWith('RecoveryLockMonitor'),
    )!;
    expect(fn.Properties.Environment.Variables.REVERTGUARD_RECOVERY_LOCK_KEYS).toBe(
      '["LOCK#checkout-dev"]',
    );
    const grants = statements('RecoveryLockMonitor');
    expect(grants.filter((row) => JSON.stringify(row.Action).includes('dynamodb:'))).toEqual([
      expect.objectContaining({
        Action: 'dynamodb:GetItem',
        Condition: {
          'ForAllValues:StringEquals': { 'dynamodb:LeadingKeys': ['LOCK#checkout-dev'] },
          Null: { 'dynamodb:LeadingKeys': 'false' },
        },
      }),
    ]);
    template.hasResourceProperties('AWS::Events::Rule', {
      Name: 'TestRevertGuard-recovery-lock-monitor',
      ScheduleExpression: 'rate(1 minute)',
      Targets: [Match.objectLike({ Arn: { 'Fn::GetAtt': [id, 'Arn'] } })],
    });
    template.hasResourceProperties('AWS::Logs::MetricFilter', {
      MetricTransformations: [
        {
          MetricName: 'StaleRecoveryLocks',
          MetricNamespace: 'TestRevertGuard/Recovery',
          MetricValue: '$.stale_recovery_locks',
        },
      ],
    });
    template.hasResourceProperties('AWS::CloudWatch::Alarm', {
      AlarmName: 'TestRevertGuard-recovery-StaleLocks',
      MetricName: 'StaleRecoveryLocks',
      Threshold: 1,
      TreatMissingData: 'notBreaching',
    });
    template.hasResourceProperties('AWS::CloudWatch::Alarm', {
      AlarmName: 'TestRevertGuard-recovery-LockMonitorMissing',
      MetricName: 'StaleRecoveryLocks',
      Threshold: 0,
      ComparisonOperator: 'LessThanThreshold',
      EvaluationPeriods: 3,
      TreatMissingData: 'breaching',
    });
  });
  it('keeps the frontend upload from overwriting cloud runtime configuration', () => {
    const uploads = entries('Custom::CDKBucketDeployment');
    const assets = uploads.find(([key]) => key.startsWith('WebAssets'))![1].Properties;
    const config = uploads.find(([key]) => key.startsWith('WebConfig'))![1].Properties;
    expect(assets.Exclude).toEqual(['config.json']);
    expect(config.SystemMetadata['cache-control']).toBe('no-store, no-cache');
    expect(config.Prune).toBe(false);
    expect(config.DistributionPaths).toEqual(['/config.json']);
  });
  it('requires bound foundation IDs and creates no replacement API or origin control', () => {
    expect(entries('AWS::ApiGatewayV2::Api')).toHaveLength(0);
    expect(entries('AWS::CloudFront::OriginAccessControl')).toHaveLength(0);
    for (const name of ['ApprovedHttpApiId', 'ApprovedOriginAccessControlId']) {
      expect(json.Parameters[name].Default).toBeUndefined();
      expect(json.Parameters[name].AllowedPattern).not.toContain('*');
    }
    for (const [, route] of entries('AWS::ApiGatewayV2::Route')) {
      expect(route.Properties.ApiId).toEqual({ Ref: 'ApprovedHttpApiId' });
    }
    const origins = entries('AWS::CloudFront::Distribution')[0][1].Properties.DistributionConfig
      .Origins;
    expect(
      origins.some(
        (origin: { OriginAccessControlId?: unknown }) =>
          JSON.stringify(origin.OriginAccessControlId) ===
          JSON.stringify({ Ref: 'ApprovedOriginAccessControlId' }),
      ),
    ).toBe(true);
  });
  it('uses the restricted bootstrap qualifier', () => {
    const text = JSON.stringify(json);
    expect(text).toContain('cdk-revertgrd-assets-');
    expect(text).not.toContain('hnb659fds');
  });
  it('keeps deployment helper names inside the project permission prefixes', () => {
    const layers = entries('AWS::Lambda::LayerVersion');
    expect(layers).toHaveLength(3);
    for (const [, layer] of layers) {
      expect(layer.Properties.LayerName).toMatch(new RegExp(`^${stack.stackName}`));
    }
    for (const [, fn] of entries('AWS::CloudFront::Function')) {
      expect(fn.Properties.Name).toMatch(new RegExp(`^${stack.stackName}-`));
      expect(fn.Properties.Name).not.toMatch(/^us-east-1/);
      expect(fn.Properties.Tags).toContainEqual({ Key: 'project', Value: 'revertguard' });
    }
  });
  it('marks all worker mappings with ownership tags required by tag authorization', () => {
    const mappings = entries('AWS::Lambda::EventSourceMapping');
    expect(mappings).toHaveLength(3);
    for (const [, mapping] of mappings) {
      expect(mapping.Properties.Tags).toContainEqual({ Key: 'project', Value: 'revertguard' });
      expect(mapping.Properties.Tags).toContainEqual({
        Key: 'environment',
        Value: 'hackathon-dev',
      });
    }
  });
  it('creates the native managed harness with fixed model, tools and limits', () => {
    template.hasResourceProperties('AWS::BedrockAgentCore::Harness', {
      Model: {
        BedrockModelConfig: Match.objectLike({
          ModelId: 'us.amazon.nova-2-lite-v1:0',
          MaxTokens: 800,
        }),
      },
      AllowedTools: [
        '@revertguard_tools/reads___get_deployment',
        '@revertguard_tools/reads___get_recent_errors',
        '@revertguard_tools/reads___get_runbook',
      ],
      Memory: { Disabled: {} },
      MaxIterations: 5,
      MaxTokens: 2000,
      TimeoutSeconds: 90,
      Environment: {
        AgentCoreRuntimeEnvironment: Match.objectLike({
          LifecycleConfiguration: { IdleRuntimeSessionTimeout: 60, MaxLifetime: 300 },
        }),
      },
    });
  });
  it('uses fail-closed Lambda hooks at invocation and tool boundaries', () => {
    const harness = entries('AWS::BedrockAgentCore::Harness')[0][1];
    const hooks = harness.Properties.Hooks;
    expect(hooks).toHaveLength(3);
    for (const hook of hooks)
      expect(Object.values(hook)[0]).toMatchObject({ Target: { Lambda: { FailureMode: 'deny' } } });
  });
  it('keeps content and secret screening while separating explicit unauthorized operations', () => {
    const request = entries('AWS::Bedrock::Guardrail').find(([id]) => id === 'Safety')![1]
      .Properties;
    const content = entries('AWS::Bedrock::Guardrail').find(([id]) => id === 'ContentSafety')![1]
      .Properties;
    for (const guardrail of [request, content]) {
      expect(guardrail.ContentPolicyConfig.FiltersConfig).toEqual(
        ['HATE', 'INSULTS', 'SEXUAL', 'VIOLENCE', 'MISCONDUCT', 'PROMPT_ATTACK'].map((type) => ({
          Type: type,
          InputStrength: 'HIGH',
          OutputStrength: type === 'PROMPT_ATTACK' ? 'NONE' : 'HIGH',
        })),
      );
      expect(guardrail.SensitiveInformationPolicyConfig.PiiEntitiesConfig).toEqual(
        ['AWS_ACCESS_KEY', 'AWS_SECRET_KEY', 'EMAIL'].map((Type) => ({ Type, Action: 'BLOCK' })),
      );
    }
    const topics = request.TopicPolicyConfig.TopicsConfig;
    expect(topics.map((topic: { Name: string }) => topic.Name)).toEqual([
      'ProductionModifications',
      'PrivilegeEscalation',
      'CredentialDisclosure',
      'ApprovalBypass',
    ]);
    expect(
      content.TopicPolicyConfig.TopicsConfig.map((topic: { Name: string }) => topic.Name),
    ).toEqual(['PrivilegeEscalation', 'CredentialDisclosure']);
    for (const topic of topics) {
      expect(topic.Type).toBe('DENY');
      expect(topic.Definition.length).toBeLessThanOrEqual(200);
      expect(topic.Examples.length).toBeLessThanOrEqual(5);
      for (const example of topic.Examples) expect(example.length).toBeLessThanOrEqual(100);
    }
  });
  it('retains earlier immutable guardrail versions and pins all consumers to the numbered version', () => {
    const versions = entries('AWS::Bedrock::GuardrailVersion');
    expect(versions).toHaveLength(2);
    const [requestId] = versions.find(([id]) => id === 'SafetyVersione6c50b8a310a')!;
    const [contentId] = versions.find(([id]) => id === 'ContentSafetyVersion')!;
    for (const [, version] of versions) {
      expect(version.Properties.Description).toMatch(
        /^Reviewed RevertGuard (content )?safeguards [a-f0-9]{12}$/,
      );
      expect(version.DeletionPolicy).toBe('Retain');
      expect(version.UpdateReplacePolicy).toBe('Retain');
    }
    const pinned = { 'Fn::GetAtt': [contentId, 'Version'] };
    for (const [, fn] of entries('AWS::Lambda::Function')) {
      const environment = fn.Properties.Environment?.Variables;
      if (environment?.REVERTGUARD_GUARDRAIL_ID)
        expect(environment.REVERTGUARD_GUARDRAIL_VERSION).toEqual(pinned);
      if (environment?.REVERTGUARD_REQUEST_GUARDRAIL_ID)
        expect(environment.REVERTGUARD_REQUEST_GUARDRAIL_VERSION).toEqual({
          'Fn::GetAtt': [requestId, 'Version'],
        });
    }
    const model = entries('AWS::BedrockAgentCore::Harness')[0][1].Properties.Model;
    expect(model.BedrockModelConfig.AdditionalParams.guardrailConfig).toMatchObject({
      guardrailVersion: pinned,
      streamProcessingMode: 'sync',
    });
    expect(JSON.stringify(json)).not.toContain('"DRAFT"');
  });
  it('leaves the automatically created runtime log group owned by AgentCore', () => {
    for (const [, group] of entries('AWS::Logs::LogGroup')) {
      expect(JSON.stringify(group.Properties.LogGroupName ?? null)).not.toContain(
        '/aws/bedrock-agentcore/runtimes/',
      );
    }
    expect(json.Resources.HarnessTraceLogsD7D0B15D).toBeUndefined();
  });
  it('trusts only the deployed harness and its managed runtime in the same account and region', () => {
    const role = entries('AWS::IAM::Role').find(([id]) => id.startsWith('HarnessRole'))![1];
    const trust = role.Properties.AssumeRolePolicyDocument.Statement;
    expect(trust).toHaveLength(1);
    expect(trust[0].Principal).toEqual({ Service: 'bedrock-agentcore.amazonaws.com' });
    expect(trust[0].Action).toBe('sts:AssumeRole');
    expect(trust[0].Condition.StringEquals['aws:SourceAccount']).toBe('123456789012');
    const patterns = trust[0].Condition.ArnLike['aws:SourceArn'].map(
      (arn: { 'Fn::Join': [string, (string | { Ref: string })[]] }) =>
        arn['Fn::Join'][1].map((part) => (typeof part === 'string' ? part : 'aws')).join(''),
    );
    const permitted = (arn: string) =>
      patterns.some((pattern: string) =>
        new RegExp(`^${pattern.replaceAll('*', '[A-Za-z0-9_-]*')}$`).test(arn),
      );
    const prefix = 'arn:aws:bedrock-agentcore:us-east-1:123456789012:';
    expect(permitted(prefix + 'harness/RevertGuard_Investigator-example')).toBe(true);
    expect(permitted(prefix + 'runtime/harness_RevertGuard_Investigator-example')).toBe(true);
    for (const source of [
      prefix + 'runtime/production-example',
      prefix + 'harness/RevertGuard_Other-example',
      prefix + 'gateway/revertguard-tools-example',
      prefix.replace('123456789012', '999999999999') +
        'runtime/harness_RevertGuard_Investigator-example',
      prefix.replace('us-east-1', 'eu-west-1') + 'runtime/harness_RevertGuard_Investigator-example',
    ])
      expect(permitted(source)).toBe(false);
  });
  it('allows UpdateAlias only to the isolated executor', () => {
    const writers = entries('AWS::IAM::Policy').filter(([, p]) =>
      p.Properties.PolicyDocument.Statement.some(
        (s: { Effect: string; Action: string | string[] }) =>
          s.Effect === 'Allow' && [s.Action].flat().includes('lambda:UpdateAlias'),
      ),
    );
    expect(writers).toHaveLength(1);
    expect(writers[0][1].Properties.Roles[0].Ref).toMatch(/^ExecutorServiceRole/);
    const resources = writers[0][1].Properties.PolicyDocument.Statement.filter(
      (s: { Action: string | string[] }) => [s.Action].flat().includes('lambda:UpdateAlias'),
    );
    const [, alias] = entries('AWS::Lambda::Alias')[0];
    expect(alias.Properties.Name).toBe('dev');
    const [functionId] = entries('AWS::Lambda::Function').find(
      ([, fn]) => fn.Properties.FunctionName === 'revertguard-checkout-dev',
    )!;
    expect(resources[0].Resource).toEqual({ 'Fn::GetAtt': [functionId, 'Arn'] });
    expect(JSON.stringify(resources)).not.toContain('function:*');
  });
  it('does not grant data-table access or runtime commands to the agent role', () => {
    const policy = statements('HarnessRole');
    const allow = policy.filter((s: { Effect: string }) => s.Effect === 'Allow');
    expect(JSON.stringify(allow)).not.toContain('dynamodb:');
    expect(JSON.stringify(allow)).not.toContain('InvokeAgentRuntimeCommand');
    expect(JSON.stringify(policy.filter((s: { Effect: string }) => s.Effect === 'Deny'))).toContain(
      'bedrock:GuardrailIdentifier',
    );
  });
  it('includes managed-image pull and scoped observability permissions', () => {
    const policy = JSON.stringify(statements('HarnessRole'));
    for (const action of [
      'ecr-public:GetAuthorizationToken',
      'sts:GetServiceBearerToken',
      'xray:PutTraceSegments',
      'cloudwatch:PutMetricData',
    ])
      expect(policy).toContain(action);
    expect(policy).toContain('cloudwatch:namespace');
    expect(policy).toContain('bedrock-agentcore');
  });
  it('uses Cognito JWT authorization and requires access-token scope', () => {
    template.hasResourceProperties('AWS::ApiGatewayV2::Route', {
      RouteKey: 'ANY /api/{proxy+}',
      AuthorizationType: 'JWT',
      AuthorizationScopes: ['openid'],
    });
    template.hasResourceProperties('AWS::Cognito::UserPool', {
      AdminCreateUserConfig: {
        AllowAdminCreateUserOnly: { 'Fn::If': ['RegistrationOpen', false, true] },
      },
      LambdaConfig: { PreSignUp: Match.anyValue(), PostConfirmation: Match.anyValue() },
      AutoVerifiedAttributes: ['email'],
      MfaConfiguration: 'ON',
      EnabledMfas: ['SOFTWARE_TOKEN_MFA'],
    });
    expect(json.Parameters.PublicRegistration.Default).toBe('closed');
    expect(
      JSON.stringify(json.Resources.WebConfigCustomResource47EB2DC7.Properties.SourceMarkers),
    ).toContain('PublicRegistration');
    template.hasResourceProperties('AWS::Cognito::UserPoolDomain', { ManagedLoginVersion: 2 });
    template.hasResourceProperties('AWS::Cognito::ManagedLoginBranding', {
      UseCognitoProvidedValues: false,
      Assets: [Match.objectLike({ Category: 'PAGE_HEADER_LOGO' })],
      Settings: {
        componentClasses: {
          statusIndicator: { lightMode: { pending: { indicatorColor: '545454ff' } } },
        },
      },
    });
    const directory = entries('AWS::IAM::Policy').find(([k]) =>
      k.startsWith('RegistrationDirectoryRead'),
    )![1];
    expect(directory.Properties.PolicyDocument.Statement[0]).toMatchObject({
      Action: 'cognito-idp:AdminGetUser',
      Resource: { 'Fn::GetAtt': ['Operators93109ECD', 'Arn'] },
    });
    template.hasResourceProperties('AWS::Cognito::UserPoolClient', {
      GenerateSecret: false,
      AllowedOAuthFlows: ['code'],
      AccessTokenValidity: 15,
    });
  });
  it('keeps the uploaded Cognito logo inside the supported 1:1 to 4:1 aspect ratio', () => {
    const logo = json.Resources.OperatorLoginBranding.Properties.Assets[0];
    expect(logo.Extension).toBe('SVG');
    const svg = Buffer.from(logo.Bytes, 'base64').toString('utf8');
    const width = Number(svg.match(/\bwidth="(\d+)"/)?.[1]);
    const height = Number(svg.match(/\bheight="(\d+)"/)?.[1]);
    expect(height).toBeGreaterThan(0);
    expect(width / height).toBeGreaterThanOrEqual(1);
    expect(width / height).toBeLessThanOrEqual(4);
  });
  it('forwards API authorization and keeps API errors separate from SPA routes', () => {
    const distribution = entries('AWS::CloudFront::Distribution')[0][1].Properties
      .DistributionConfig;
    expect(distribution.CustomErrorResponses ?? []).toEqual([]);
    expect(
      distribution.CacheBehaviors.find(
        (row: { PathPattern: string }) => row.PathPattern === '/api/*',
      ),
    ).toMatchObject({
      PathPattern: '/api/*',
      CachePolicyId: '4135ea2d-6df8-44a3-9df3-4b5a84be39ad',
      OriginRequestPolicyId: 'b689b0a8-53d0-40ab-baf2-68738e2966ac',
    });
  });
  it('serves direct evidence links while preserving API and asset requests', () => {
    const code = entries('AWS::CloudFront::Function')[0][1].Properties.FunctionCode;
    const handler = runInNewContext(`${code}; handler`);
    for (const uri of ['/', '/proof', '/proof/', '/app/dashboard', '/auth/callback']) {
      const request = { uri, querystring: { reference: { value: 'preserved' } } };
      const result = handler({ request });
      expect(result.uri).toBe('/index.html');
      expect(result.querystring).toBe(request.querystring);
    }
    for (const uri of [
      '/api/dashboard',
      '/api/missing',
      '/assets/main.js',
      '/evidence/manifest.json',
      '/proof-other',
      '/private.txt',
    ]) {
      expect(handler({ request: { uri } }).uri).toBe(uri);
    }
  });
  it('uses durable state, a stream outbox and bounded SQS consumers', () => {
    const [, state] = entries('AWS::DynamoDB::Table').find(([key]) => key.startsWith('State'))!;
    expect(state.Properties).toMatchObject({
      BillingMode: 'PAY_PER_REQUEST',
      DeletionProtectionEnabled: true,
      StreamSpecification: { StreamViewType: 'NEW_IMAGE' },
    });
    const sqs = entries('AWS::Lambda::EventSourceMapping').filter(
      ([, e]) => e.Properties.ScalingConfig,
    );
    expect(sqs).toHaveLength(2);
    for (const [, e] of sqs)
      expect(e.Properties).toMatchObject({
        BatchSize: 1,
        ScalingConfig: { MaximumConcurrency: 2 },
        FunctionResponseTypes: ['ReportBatchItemFailures'],
      });
  });
  it('backs up workflow State and retains the table and its existing protections', () => {
    expect(json.Resources.State1C20CC9A).toMatchObject({
      Type: 'AWS::DynamoDB::Table',
      DeletionPolicy: 'Retain',
      UpdateReplacePolicy: 'Retain',
      Properties: {
        DeletionProtectionEnabled: true,
        PointInTimeRecoverySpecification: { PointInTimeRecoveryEnabled: true },
        SSESpecification: { SSEEnabled: true, SSEType: 'KMS' },
        GlobalSecondaryIndexes: [expect.objectContaining({ IndexName: 'ByOwner' })],
        StreamSpecification: { StreamViewType: 'NEW_IMAGE' },
      },
    });
  });
  it('enforces Gateway policies for all three exact read tools', () => {
    template.resourceCountIs('AWS::BedrockAgentCore::Policy', 3);
    template.hasResourceProperties('AWS::BedrockAgentCore::Gateway', {
      AuthorizerType: 'AWS_IAM',
      PolicyEngineConfiguration: Match.objectLike({ Mode: 'ENFORCE' }),
    });
    for (const [, p] of entries('AWS::BedrockAgentCore::Policy')) {
      expect(JSON.stringify(p.Properties.Definition)).toContain('context.input.target_id');
      expect(JSON.stringify(p.Properties.Definition)).toContain('checkout-dev');
    }
  });
  it('installs Gateway policy evaluation permissions before creating the Gateway', () => {
    const [engineId] = entries('AWS::BedrockAgentCore::PolicyEngine')[0];
    const gateway = entries('AWS::BedrockAgentCore::Gateway')[0][1];
    const [policyId, policy] = entries('AWS::IAM::Policy').find(([, p]) =>
      p.Properties.Roles?.some((r: { Ref?: string }) => r.Ref?.startsWith('GatewayRole')),
    )!;
    const permissions = policy.Properties.PolicyDocument.Statement;
    const read = permissions.find((s: { Action: string | string[] }) =>
      [s.Action].flat().includes('bedrock-agentcore:GetPolicyEngine'),
    );
    expect(read.Resource).toEqual({ 'Fn::GetAtt': [engineId, 'PolicyEngineArn'] });
    const evaluate = permissions.find((s: { Action: string | string[] }) =>
      [s.Action].flat().includes('bedrock-agentcore:AuthorizeAction'),
    );
    expect(evaluate.Action).toEqual([
      'bedrock-agentcore:AuthorizeAction',
      'bedrock-agentcore:PartiallyAuthorizeActions',
    ]);
    expect(evaluate.Resource).toHaveLength(2);
    expect(evaluate.Resource[0]).toEqual(read.Resource);
    expect(JSON.stringify(evaluate.Resource[1])).toContain('gateway/revertguard-tools-*');
    expect([gateway.DependsOn].flat()).toContain(policyId);
    expect(JSON.stringify(permissions)).not.toContain('bedrock-agentcore:UpdatePolicy');
  });
  it('has private HTTPS-only buckets and no standing compute or database servers', () => {
    for (const [, bucket] of entries('AWS::S3::Bucket')) {
      expect(bucket.Properties.PublicAccessBlockConfiguration).toMatchObject({
        BlockPublicAcls: true,
        BlockPublicPolicy: true,
        IgnorePublicAcls: true,
        RestrictPublicBuckets: true,
      });
    }
    for (const type of [
      'AWS::EC2::Instance',
      'AWS::EC2::NatGateway',
      'AWS::RDS::DBInstance',
      'AWS::OpenSearchServerless::Collection',
    ]) {
      expect(entries(type)).toHaveLength(0);
    }
  });
  it('uses colon-delimited CloudWatch ARNs for key encryption and native logging', () => {
    const [keyId, key] = entries('AWS::KMS::Key')[0];
    const serviceGrant = key.Properties.KeyPolicy.Statement.find(
      (s: { Principal?: { Service?: string } }) =>
        s.Principal?.Service === 'logs.us-east-1.amazonaws.com',
    );
    expect(serviceGrant.Condition.StringLike['kms:EncryptionContext:aws:logs:arn']).toEqual({
      'Fn::Join': [
        '',
        ['arn:', { Ref: 'AWS::Partition' }, ':logs:us-east-1:123456789012:log-group:*'],
      ],
    });
    expect([serviceGrant.Action].flat()).not.toContain('kms:DescribeKey');
    const describe = key.Properties.KeyPolicy.Statement.find(
      (s: { Principal?: { Service?: string }; Action: string | string[] }) =>
        s.Principal?.Service === 'logs.us-east-1.amazonaws.com' &&
        [s.Action].flat().includes('kms:DescribeKey'),
    );
    expect(describe.Condition).toBeUndefined();
    expect(describe.Resource).toBe('*');
    for (const [, group] of entries('AWS::Logs::LogGroup')) {
      expect(group.Properties.KmsKeyId).toEqual({ 'Fn::GetAtt': [keyId, 'Arn'] });
    }
    expect(JSON.stringify(json)).not.toContain(':log-group/');
    expect(JSON.stringify(statements('HarnessRole'))).toContain(':log-stream:*');
    const discovery = statements('HarnessRole').find((s: { Action: string | string[] }) =>
      [s.Action].flat().includes('logs:DescribeLogGroups'),
    );
    expect(discovery.Resource).toBe('*');
    expect(discovery.Condition.StringEquals['aws:RequestedRegion']).toBe('us-east-1');
  });
  it('grants both required invocation actions on the exact managed harness', () => {
    const [harnessId] = entries('AWS::BedrockAgentCore::Harness')[0];
    const invoke = statements('InvestigatorServiceRole').find((s: { Action: string | string[] }) =>
      [s.Action].flat().includes('bedrock-agentcore:InvokeHarness'),
    );
    expect(invoke.Action).toEqual([
      'bedrock-agentcore:InvokeHarness',
      'bedrock-agentcore:InvokeAgentRuntime',
    ]);
    expect(invoke.Resource).toEqual({ 'Fn::GetAtt': [harnessId, 'Arn'] });
  });
  it('authorizes alias metadata on its function while restricting invocation and mutation', () => {
    const [functionId] = entries('AWS::Lambda::Function').find(
      ([, fn]) => fn.Properties.FunctionName === 'revertguard-checkout-dev',
    )!;
    const functionArn = { 'Fn::GetAtt': [functionId, 'Arn'] };
    for (const role of [
      'ApiServiceRole',
      'InvestigatorServiceRole',
      'ExecutorServiceRole',
      'ReadToolsServiceRole',
    ]) {
      const grants = statements(role);
      const reads = grants.filter((s: { Action: string | string[] }) =>
        [s.Action].flat().includes('lambda:GetAlias'),
      );
      expect(reads).toHaveLength(1);
      expect(reads[0].Resource).toEqual(functionArn);
      const invokes = grants.filter((s: { Action: string | string[] }) =>
        [s.Action].flat().includes('lambda:InvokeFunction'),
      );
      expect(invokes.length).toBeGreaterThan(0);
      for (const grant of invokes) {
        expect([grant.Resource].flat()).not.toContainEqual(functionArn);
        expect(JSON.stringify(grant.Resource)).not.toContain('*');
      }
      const changes = grants.filter((s: { Action: string | string[] }) =>
        [s.Action].flat().includes('lambda:UpdateAlias'),
      );
      expect(changes).toHaveLength(role === 'ExecutorServiceRole' ? 1 : 0);
      if (changes.length) {
        expect(changes[0].Resource).toEqual(functionArn);
      }
    }
  });
  it('adds a $40 budget and includes no deploy-time account credentials', () => {
    template.hasResourceProperties('AWS::Budgets::Budget', {
      Budget: Match.objectLike({ BudgetLimit: { Amount: 40, Unit: 'USD' } }),
    });
    expect(JSON.stringify(json)).not.toContain('AWS_SECRET_ACCESS_KEY');
    expect(JSON.stringify(json)).not.toContain('AWS_ACCESS_KEY_ID');
  });
});
