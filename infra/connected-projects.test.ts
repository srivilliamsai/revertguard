import { App } from 'aws-cdk-lib';
import { Template } from 'aws-cdk-lib/assertions';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { loadConnectionPlans } from './connected-projects';
import { RevertGuardStack } from './stack';

const root = resolve(import.meta.dirname, '..');
const original = process.env.REVERTGUARD_CONNECTION_PLANS;
afterEach(() => {
  if (original) process.env.REVERTGUARD_CONNECTION_PLANS = original;
  else delete process.env.REVERTGUARD_CONNECTION_PLANS;
});

describe('reviewed connected-project infrastructure', () => {
  it('recomputes exact policies and isolates tools, harness, signals and CI guard', () => {
    process.env.REVERTGUARD_CONNECTION_PLANS = resolve(root, 'infra/fixtures/connection-plan.json');
    const plan = loadConnectionPlans(root, '123456789012')[0];
    expect(plan.read_policy.Statement.some((row) => row.Action === '*')).toBe(false);
    const app = new App();
    const stack = new RevertGuardStack(app, 'ConnectedTest', {
      env: { account: '123456789012', region: 'us-east-1' },
    });
    const template = Template.fromStack(stack).toJSON();
    const resources = Object.entries<any>(template.Resources);
    const short = plan.project_key.slice(0, 12);
    const prefix = `Project${short}`;
    const harnesses = resources.filter(([, row]) => row.Type === 'AWS::BedrockAgentCore::Harness');
    expect(harnesses).toHaveLength(2);
    const connected = harnesses.find(([key]) => key.startsWith(prefix))![1];
    expect(connected.Properties.HarnessName).toBe(`RevertGuard_Project_${short}`);
    expect(connected.Properties.AllowedTools).toHaveLength(3);
    expect(connected.Properties.SystemPrompt[0].Text).toContain('Investigate only payments-dev');
    const nativeTools = resources.find(
      ([key, row]) => key.startsWith(`${prefix}ReadTools`) && row.Type === 'AWS::Lambda::Function',
    )![1];
    const env = nativeTools.Properties.Environment.Variables;
    expect(env.REVERTGUARD_PROJECT_KEY).toBe(plan.project_key);
    expect(env.REVERTGUARD_TARGET_ID).toBe('payments-dev');
    expect(env.REVERTGUARD_PROJECT_BINDINGS).toBeUndefined();
    expect(env.REVERTGUARD_TOOL_BINDINGS).not.toContain('harness_arn');
    const projectPolicies = resources
      .filter(
        ([key, row]) => key.startsWith(`${prefix}ReadTools`) && row.Type === 'AWS::IAM::Policy',
      )
      .flatMap(([, row]) => row.Properties.PolicyDocument.Statement);
    const ddb = projectPolicies.find((row) =>
      JSON.stringify(row.Action).includes('dynamodb:GetItem'),
    );
    expect(JSON.stringify(ddb.Condition)).toContain(`PROJECT#${plan.project_key}`);
    expect(JSON.stringify(ddb.Condition)).not.toContain('INC#');
    expect(
      projectPolicies.some((row) => JSON.stringify(row.Action).includes('UpdateService')),
    ).toBe(false);
    const guard = resources.find(
      ([key, row]) =>
        key.startsWith(`${prefix}DeploymentGuard`) && row.Type === 'AWS::Lambda::Function',
    )![1];
    expect(guard.Properties.Handler).toContain('deployment_guard_handler');
    expect(guard.Properties.FunctionName).toBe(`ConnectedTest-${short}-guard`);
    const rules = resources.filter(
      ([key, row]) => key.startsWith(prefix) && row.Type === 'AWS::Events::Rule',
    );
    expect(rules).toHaveLength(2);
    expect(rules.map(([, row]) => row.Properties.EventPattern.resources)).toEqual(
      plan.event_sources.map((arn) => [arn]),
    );
    const monitor = resources.find(
      ([key, row]) => key.startsWith('RecoveryLockMonitor') && row.Type === 'AWS::Lambda::Function',
    )![1];
    const expectedLocks = [
      'LOCK#checkout-dev',
      `PROJECTDATA#${plan.project_key}#LOCK#payments-dev`,
    ];
    expect(
      JSON.parse(monitor.Properties.Environment.Variables.REVERTGUARD_RECOVERY_LOCK_KEYS),
    ).toEqual(expectedLocks);
    const signalAlarms = resources.filter(
      ([, row]) =>
        row.Type === 'AWS::CloudWatch::Alarm' &&
        row.Properties.AlarmName.startsWith(`ConnectedTest-recovery-${prefix}Signal`),
    );
    expect(signalAlarms.map(([, row]) => row.Properties.MetricName).sort()).toEqual([
      'ApproximateNumberOfMessagesVisible',
      'AsyncEventAge',
      'AsyncEventsDropped',
    ]);
    for (const [, alarm] of signalAlarms) {
      expect(alarm.Condition).toBeUndefined();
      expect(JSON.stringify(alarm.Properties.Dimensions)).toContain(prefix);
    }
    const executorPolicies = resources
      .filter(([key, row]) => key.startsWith('Executor') && row.Type === 'AWS::IAM::Policy')
      .flatMap(([, row]) => row.Properties.PolicyDocument.Statement);
    const passRole = executorPolicies.find((row) =>
      JSON.stringify(row.Action).includes('iam:PassRole'),
    );
    expect(passRole.Condition.StringEquals['iam:PassedToService']).toBe('ecs-tasks.amazonaws.com');
    expect(passRole.Resource).toEqual([
      'arn:aws:iam::123456789012:role/payments-dev-execution',
      'arn:aws:iam::123456789012:role/payments-dev-task',
    ]);
    app.synth();
  }, 20_000);
  it('rejects a different deployment account before synthesis', () => {
    process.env.REVERTGUARD_CONNECTION_PLANS = resolve(root, 'infra/fixtures/connection-plan.json');
    expect(() => loadConnectionPlans(root, '999999999999')).toThrow();
  });
});
