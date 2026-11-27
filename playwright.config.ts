import { defineConfig, devices } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export default defineConfig({
  testDir: './e2e',
  testIgnore: '**/preview.spec.ts',
  fullyParallel: false,
  workers: 1,
  maxFailures: 1,
  use: { baseURL: 'http://127.0.0.1:5187', trace: 'retain-on-failure' },
  webServer: {
    command: 'npm run dev',
    url: 'http://127.0.0.1:5187',
    reuseExistingServer: false,
    timeout: 30000,
    env: { REVERTGUARD_DB: join(tmpdir(), `revertguard-e2e-${randomUUID()}.sqlite3`) },
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
