// Explicitly offline: no credentials, lookups, notices, telemetry or account discovery.
import { spawnSync } from 'node:child_process';
import { resolve } from 'node:path';

const env = { ...process.env };
for (const key of Object.keys(env)) {
  if (key.startsWith('AWS_') || key.startsWith('CDK_')) delete env[key];
}
Object.assign(env, {
  CDK_DEFAULT_ACCOUNT: '123456789012',
  CDK_DEFAULT_REGION: 'us-east-1',
  CDK_DISABLE_VERSION_CHECK: 'true',
  AWS_EC2_METADATA_DISABLED: 'true',
  AWS_CONFIG_FILE: process.platform === 'win32' ? 'NUL' : '/dev/null',
  AWS_SHARED_CREDENTIALS_FILE: process.platform === 'win32' ? 'NUL' : '/dev/null',
});
const result = spawnSync(
  process.execPath,
  [
    resolve('node_modules/aws-cdk/bin/cdk'),
    'synth',
    '--strict',
    '--quiet',
    '--no-lookups',
    '--telemetry=false',
    '--notices=false',
    ...process.argv.slice(2),
  ],
  { stdio: 'inherit', env },
);
if (result.error) {
  console.error('Offline synthesis could not start.');
  process.exit(1);
}
process.exit(result.status ?? 1);
