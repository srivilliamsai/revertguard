import { resolve } from 'node:path';
import { CfnCondition, CfnParameter, Fn, RemovalPolicy, Stack } from 'aws-cdk-lib';
import * as cognito from 'aws-cdk-lib/aws-cognito';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import type { ILogGroup } from 'aws-cdk-lib/aws-logs';

export function configureRegistration(stack: Stack, pool: cognito.UserPool, logGroup: ILogGroup) {
  const mode = new CfnParameter(stack, 'PublicRegistration', {
    type: 'String',
    default: 'closed',
    allowedValues: ['closed', 'open'],
    description: 'Open up to five new registrations after verifying existing operator sign-in.',
  });
  const open = new CfnCondition(stack, 'RegistrationOpen', {
    expression: Fn.conditionEquals(mode.valueAsString, 'open'),
  });
  const directory = pool.node.defaultChild as cognito.CfnUserPool;
  directory.addPropertyOverride(
    'AdminCreateUserConfig.AllowAdminCreateUserOnly',
    Fn.conditionIf(open.logicalId, false, true),
  );

  const ledger = new dynamodb.Table(stack, 'SignupLedger', {
    partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
    billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
    removalPolicy: RemovalPolicy.RETAIN,
    deletionProtection: true,
    pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: true },
  });
  const trigger = new lambda.Function(stack, 'Registration', {
    code: lambda.Code.fromAsset(resolve(import.meta.dirname, 'registration'), {
      exclude: ['__pycache__', '*.pyc'],
    }),
    runtime: lambda.Runtime.PYTHON_3_14,
    architecture: lambda.Architecture.ARM_64,
    handler: 'trigger.handler',
    logGroup,
    environment: { REGISTRATION_TABLE: ledger.tableName },
  });
  ledger.grant(trigger, 'dynamodb:GetItem', 'dynamodb:UpdateItem');
  // Separate this exact-pool grant from the function's creation dependency on its role.
  new iam.Policy(stack, 'RegistrationDirectoryRead', {
    roles: [trigger.role!],
    statements: [
      new iam.PolicyStatement({
        actions: ['cognito-idp:AdminGetUser'],
        resources: [pool.userPoolArn],
      }),
    ],
  });
  pool.addTrigger(cognito.UserPoolOperation.PRE_SIGN_UP, trigger);
  pool.addTrigger(cognito.UserPoolOperation.POST_CONFIRMATION, trigger);
  return { mode: mode.valueAsString, ledger };
}

export function brandLogin(
  stack: Stack,
  pool: cognito.UserPool,
  client: cognito.UserPoolClient,
  domain: cognito.UserPoolDomain,
) {
  const wordmark =
    '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="64" viewBox="0 -8 240 64"><path d="M22 6 36 12v11c0 10-14 17-14 17S8 33 8 23V12Z" fill="none" stroke="#0a0a0a" stroke-width="2.5"/><path d="m15 23 5 5 9-11" fill="none" stroke="#0a0a0a" stroke-width="2.5"/><text x="46" y="33" fill="#0a0a0a" font-family="Arial,sans-serif" font-size="31">RevertGuard</text></svg>';
  const branding = new cognito.CfnManagedLoginBranding(stack, 'OperatorLoginBranding', {
    userPoolId: pool.userPoolId,
    clientId: client.userPoolClientId,
    useCognitoProvidedValues: false,
    assets: [
      {
        category: 'PAGE_HEADER_LOGO',
        colorMode: 'LIGHT',
        extension: 'SVG',
        bytes: Buffer.from(wordmark).toString('base64'),
      },
    ],
    settings: {
      categories: {
        global: {
          colorSchemeMode: 'LIGHT',
          pageHeader: { enabled: true },
          pageFooter: { enabled: false },
        },
      },
      componentClasses: {
        buttons: { borderRadius: 16 },
        focusState: { lightMode: { borderColor: '333333ff' } },
        statusIndicator: { lightMode: { pending: { indicatorColor: '545454ff' } } },
      },
      components: {
        pageHeader: {
          logo: { enabled: true, location: 'START' },
          lightMode: { background: { color: 'ffffffff' }, borderColor: 'e6e3deff' },
        },
        pageBackground: { image: { enabled: false }, lightMode: { color: 'f9f8f6ff' } },
        form: {
          borderRadius: 12,
          lightMode: { backgroundColor: 'ffffffff', borderColor: 'dedbd5ff' },
        },
        pageText: {
          lightMode: {
            headingColor: '0a0a0aff',
            bodyColor: '242424ff',
            descriptionColor: '545454ff',
          },
        },
        primaryButton: {
          lightMode: {
            defaults: { backgroundColor: '0a0a0aff', textColor: 'ffffffff' },
            hover: { backgroundColor: '292929ff', textColor: 'ffffffff' },
            active: { backgroundColor: '141414ff', textColor: 'ffffffff' },
          },
        },
      },
    },
  });
  branding.node.addDependency(domain);
}
