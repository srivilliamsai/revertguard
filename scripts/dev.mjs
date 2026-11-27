import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';

const python = resolve('.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
if (!existsSync(python)) {
  console.error('Python dependencies are missing. Run uv sync first.');
  process.exit(1);
}

const processes = [
  spawn(
    python,
    [
      '-m',
      'uvicorn',
      'revertguard.api:create_app',
      '--factory',
      '--host',
      '127.0.0.1',
      '--port',
      '8187',
    ],
    { stdio: 'inherit' },
  ),
  spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1'], {
    stdio: 'inherit',
  }),
];
let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const p of processes) p.kill('SIGTERM');
  process.exitCode = code;
}
for (const p of processes) {
  p.on('error', (error) => {
    console.error(error.message);
    stop(1);
  });
  p.on('exit', (code) => {
    if (!stopping) stop(code ?? 1);
  });
}
process.on('SIGINT', () => stop());
process.on('SIGTERM', () => stop());
