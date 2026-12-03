import { aws_dynamodb as dynamodb, aws_iam as iam, aws_lambda as lambda } from 'aws-cdk-lib';
import type { ConnectionPlan } from './connected-projects';

export const recoveryControlKey = 'CONTROL#RECOVERY';

export function grantStateItems(
  principal: lambda.Function,
  table: dynamodb.Table,
  actions: string[],
  keys: string[],
) {
  principal.addToRolePolicy(
    new iam.PolicyStatement({
      actions: actions.map((action) => `dynamodb:${action}`),
      resources: [table.tableArn],
      conditions: {
        'ForAllValues:StringLike': { 'dynamodb:LeadingKeys': keys },
        Null: { 'dynamodb:LeadingKeys': 'false' },
      },
    }),
  );
}

export function grantRecoveryState(
  table: dynamodb.Table,
  api: lambda.Function,
  investigator: lambda.Function,
  executor: lambda.Function,
  plans: ConnectionPlan[],
) {
  // Draft projects can be registered through the API. Runtime workers receive
  // only prefixes for deployments reviewed and included in this assembly.
  const projectKey = '?'.repeat(32);
  const records = (family: string) => [family, `PROJECTDATA#${projectKey}#${family}`];
  const draftMetadata = `PROJECT#${projectKey}`;
  const releaseRecords = `RELEASE#${projectKey}#*`;
  const health = 'DASHHEALTH#*';
  const budget = 'BUDGET#BUILD';
  const apiLocks = ['LOCK#checkout-dev', `PROJECTDATA#${projectKey}#LOCK#*`];
  const batches = [...records('INC#*'), draftMetadata, releaseRecords, health];
  grantStateItems(api, table, ['BatchGetItem'], batches);
  grantStateItems(
    api,
    table,
    ['GetItem'],
    [
      ...batches,
      ...records('DECISION#*'),
      ...records('CLAIM#*'),
      ...records('REQUEST#investigate#*'),
      ...apiLocks,
      recoveryControlKey,
      budget,
    ],
  );
  grantStateItems(
    api,
    table,
    ['PutItem'],
    [
      ...records('INC#*'),
      ...records('DECISION#*'),
      ...records('JOB#investigate#*'),
      ...records('JOB#execute#*'),
      ...records('REQUEST#investigate#*'),
      ...apiLocks,
      draftMetadata,
      releaseRecords,
      `RELEASEVERSION#${projectKey}#*`,
    ],
  );
  grantStateItems(api, table, ['UpdateItem'], [health, budget]);
  grantStateItems(api, table, ['DeleteItem'], apiLocks);
  grantStateItems(
    api,
    table,
    ['ConditionCheckItem'],
    [recoveryControlKey, draftMetadata, ...apiLocks],
  );
  api.addToRolePolicy(
    new iam.PolicyStatement({
      actions: ['dynamodb:Query'],
      resources: [table.tableArn, `${table.tableArn}/index/ByOwner`],
      conditions: {
        'ForAllValues:StringEquals': { 'dynamodb:Attributes': ['pk', 'owner', 'created'] },
        StringEquals: { 'dynamodb:Select': 'SPECIFIC_ATTRIBUTES' },
        Null: { 'dynamodb:Attributes': 'false', 'dynamodb:LeadingKeys': 'false' },
      },
    }),
  );

  const approved = (family: string, rootKey = family) => [
    rootKey,
    ...plans.map((plan) => `PROJECTDATA#${plan.project_key}#${family}`),
  ];
  const approvedIncidents = approved('INC#*');
  const metadata = plans.map((plan) => `PROJECT#${plan.project_key}`);
  const releases = plans.flatMap((plan) =>
    plan.releases.map((release) => `RELEASE#${plan.project_key}#${release.id}`),
  );
  const read = [...approvedIncidents, ...metadata, ...releases, recoveryControlKey];
  const check = [recoveryControlKey, ...metadata];
  grantStateItems(investigator, table, ['GetItem'], read);
  grantStateItems(investigator, table, ['PutItem'], approvedIncidents);
  grantStateItems(investigator, table, ['ConditionCheckItem'], check);

  const decisions = approved('DECISION#*');
  const claims = approved('CLAIM#*');
  const locks = [
    'LOCK#checkout-dev',
    ...plans.map((plan) => `PROJECTDATA#${plan.project_key}#LOCK#${plan.project.id}`),
  ];
  grantStateItems(executor, table, ['GetItem'], [...read, ...decisions, ...claims, ...locks]);
  grantStateItems(executor, table, ['PutItem'], [...approvedIncidents, ...claims]);
  grantStateItems(executor, table, ['ConditionCheckItem'], [...check, ...decisions]);
  grantStateItems(executor, table, ['UpdateItem', 'DeleteItem'], locks);

  for (const role of [api, investigator, executor]) {
    table.encryptionKey?.grantEncryptDecrypt(role);
  }
}
