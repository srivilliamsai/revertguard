import { execFileSync, spawnSync } from 'node:child_process';

const git = (...args) => execFileSync('git', args, { encoding: 'utf8' });

if (!git('ls-files', '--cached', '-z')) {
  console.error('No indexed files to review. Stage your changes in the repository first.');
  process.exit(1);
}

const ignored = git(
  'ls-files',
  '--cached',
  '--ignored',
  '--exclude-per-directory=.gitignore',
  '-z',
);
const confidential = spawnSync(
  'git',
  [
    'grep',
    '--cached',
    '-I',
    '--files-with-matches',
    '--ignore-case',
    '-z',
    '--extended-regexp',
    '^[[:space:]>#*]*classification:[[:space:]]*confidential([[:space:]*]|$)',
    '--',
  ],
  { encoding: 'utf8' },
);
if (confidential.error) throw confidential.error;
if (confidential.status !== 0 && confidential.status !== 1) {
  throw new Error('Git could not check indexed files for confidentiality markings.');
}

const blocked = new Set([...ignored.split('\0'), ...confidential.stdout.split('\0')]);
blocked.delete('');
if (blocked.size) {
  console.error('Ignored or confidential files in the Git index:');
  for (const path of [...blocked].sort()) console.error(`  ${JSON.stringify(path)}`);
  process.exitCode = 1;
} else {
  console.log('Public file check passed.');
}
