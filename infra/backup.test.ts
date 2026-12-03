import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const template = JSON.parse(
  readFileSync(new URL('./recovery-backup.template.json', import.meta.url), 'utf8'),
);
const { BackupSourceRole, BackupPlan, BackupSelection, CompatibilityVault, ProtectedVault } =
  template.Resources;
const rule = BackupPlan.Properties.BackupPlan.BackupPlanRule[0];
const selection = BackupSelection.Properties.BackupSelection;
const statements = BackupSourceRole.Properties.Policies[0].PolicyDocument.Statement;
const noValue = { Ref: 'AWS::NoValue' };
const tableScope = [
  {
    'Fn::Sub':
      'arn:${AWS::Partition}:dynamodb:${AWS::Region}:${AWS::AccountId}:table/${StateTableName}',
  },
  {
    'Fn::Sub':
      'arn:${AWS::Partition}:dynamodb:${AWS::Region}:${AWS::AccountId}:table/${SignupLedgerTableName}',
  },
];

describe('owner-managed DynamoDB backups', () => {
  it('requires retention acknowledgement and starts without scheduled jobs', () => {
    expect(template.Parameters.VaultRetentionAcknowledgement).toMatchObject({
      AllowedValues: ['create-and-retain'],
    });
    expect(template.Parameters.VaultRetentionAcknowledgement).not.toHaveProperty('Default');
    expect(template.Parameters.Schedule.Default).toBe('off');
    expect(template.Conditions.ScheduleEnabled).toEqual({
      'Fn::Equals': [{ Ref: 'Schedule' }, 'daily'],
    });
    expect(BackupPlan.Condition).toBe('ScheduleEnabled');
    expect(BackupSelection.Condition).toBe('ScheduleEnabled');
    expect(CompatibilityVault).not.toHaveProperty('Condition');
    expect(ProtectedVault).not.toHaveProperty('Condition');
  });

  it('retains the vaults and uses AWS-owned encryption for protected snapshots', () => {
    for (const vault of [CompatibilityVault, ProtectedVault]) {
      expect(vault).toMatchObject({ DeletionPolicy: 'Retain', UpdateReplacePolicy: 'Retain' });
    }
    expect(ProtectedVault.Type).toBe('AWS::Backup::LogicallyAirGappedBackupVault');
    expect(ProtectedVault.Properties).not.toHaveProperty('EncryptionKeyArn');
    expect(rule.TargetBackupVault).toEqual({ Ref: 'CompatibilityVault' });
    expect(rule.TargetLogicallyAirGappedBackupVaultArn).toEqual({ Ref: 'ProtectedVault' });
    expect(rule.Lifecycle.DeleteAfterDays).toBeGreaterThanOrEqual(
      ProtectedVault.Properties.MinRetentionDays,
    );
    expect(rule.Lifecycle.DeleteAfterDays).toBeLessThanOrEqual(
      ProtectedVault.Properties.MaxRetentionDays,
    );
    expect(rule.ScheduleExpression).toBe('cron(0 5 ? * * *)');
    expect(rule.ScheduleExpressionTimezone).toBe('Etc/UTC');
  });

  it('selects only the two exact development tables and creates no workload resources', () => {
    expect(
      Object.values(template.Resources).map((resource) => (resource as { Type: string }).Type),
    ).toEqual([
      'AWS::Backup::BackupVault',
      'AWS::Backup::LogicallyAirGappedBackupVault',
      'AWS::IAM::Role',
      'AWS::Backup::BackupPlan',
      'AWS::Backup::BackupSelection',
    ]);
    expect(selection).not.toHaveProperty('ListOfTags');
    expect(selection).not.toHaveProperty('Conditions');
    expect(selection.Resources).toEqual(tableScope);
    const stateTable = new RegExp(template.Parameters.StateTableName.AllowedPattern);
    const signupLedger = new RegExp(template.Parameters.SignupLedgerTableName.AllowedPattern);
    expect(stateTable.test('RevertGuardDev-StateABC12345-FIXTURE')).toBe(true);
    expect(signupLedger.test('RevertGuardDev-SignupLedgerDEF67890-FIXTURE')).toBe(true);
    expect(stateTable.test('RevertGuardProd-StateABC12345-FIXTURE')).toBe(false);
    expect(signupLedger.test('RevertGuardDev-SignupLedger*')).toBe(false);
  });

  it('keeps the service role separate and excludes table writes, deletes and restores', () => {
    expect(selection.IamRoleArn).toEqual({ 'Fn::GetAtt': ['BackupSourceRole', 'Arn'] });
    expect(BackupSourceRole.Properties.AssumeRolePolicyDocument.Statement).toEqual([
      {
        Sid: 'TrustBackupService',
        Effect: 'Allow',
        Principal: { Service: 'backup.amazonaws.com' },
        Action: 'sts:AssumeRole',
      },
    ]);
    expect(BackupSourceRole.Properties).not.toHaveProperty('ManagedPolicyArns');
    expect(BackupSourceRole.Properties.Policies).toHaveLength(1);
    expect(statements).toHaveLength(7);
    expect(statements[0].Resource).toEqual(tableScope);
    expect(statements[0].Action).toEqual([
      'dynamodb:DescribeTable',
      'dynamodb:ListTagsOfResource',
      'dynamodb:StartAwsBackupJob',
    ]);
    expect(statements[2].Resource).toEqual({
      'Fn::Sub': 'arn:${AWS::Partition}:kms:${AWS::Region}:${AWS::AccountId}:key/${StateKeyId}',
    });
    expect(statements[3].Resource).toEqual(statements[2].Resource);
    expect(statements[4].Resource).toEqual(statements[2].Resource);
    expect(statements[3].Condition.StringEquals['kms:ViaService']).toEqual({
      'Fn::Sub': 'dynamodb.${AWS::Region}.${AWS::URLSuffix}',
    });
    expect(statements[4].Condition.Bool['kms:GrantIsForAWSResource']).toBe('true');
    expect(JSON.stringify(statements)).not.toMatch(
      /Delete|Restore|WriteData|PutItem|UpdateItem|PassRole/,
    );
  });

  it('adds the copy rule and bounded privileges only when the owner sets a destination', () => {
    const destination = { Ref: 'IndependentCopyVaultArn' };
    expect(template.Parameters.IndependentCopyVaultArn.Default).toBe('');
    expect(template.Conditions.CopyConfigured).toEqual({
      'Fn::And': [
        { Condition: 'ScheduleEnabled' },
        { 'Fn::Not': [{ 'Fn::Equals': [destination, ''] }] },
      ],
    });
    expect(rule.CopyActions).toEqual({
      'Fn::If': [
        'CopyConfigured',
        [{ DestinationBackupVaultArn: destination, Lifecycle: { DeleteAfterDays: 14 } }],
        noValue,
      ],
    });
    expect(statements[5]['Fn::If']).toEqual([
      'CopyConfigured',
      {
        Sid: 'CopyRevertGuardRecoveryPoints',
        Effect: 'Allow',
        Action: 'backup:CopyFromBackupVault',
        Resource: {
          'Fn::Sub':
            'arn:${AWS::Partition}:backup:${AWS::Region}:${AWS::AccountId}:recovery-point:*',
        },
        Condition: {
          StringEquals: {
            'aws:ResourceTag/revertguard-backup': rule.RecoveryPointTags['revertguard-backup'],
          },
          'ForAllValues:ArnEquals': { 'backup:CopyTargets': destination },
          Null: { 'backup:CopyTargets': 'false' },
        },
      },
      noValue,
    ]);
    expect(statements[6]['Fn::If']).toEqual([
      'CopyConfigured',
      {
        Sid: 'WriteApprovedCopyDestination',
        Effect: 'Allow',
        Action: ['backup:CopyIntoBackupVault', 'backup:DescribeBackupVault'],
        Resource: destination,
      },
      noValue,
    ]);
  });
});
