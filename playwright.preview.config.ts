import { defineConfig, devices } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/preview.spec.ts',
  workers: 1,
  maxFailures: 1,
  use: { baseURL: 'http://127.0.0.1:4173', trace: 'retain-on-failure' },
  webServer: [
    {
      command: 'npm run dev:api',
      url: 'http://127.0.0.1:8187/api/health',
      reuseExistingServer: false,
      timeout: 30000,
      env: { REVERTGUARD_DB: join(tmpdir(), `revertguard-preview-${randomUUID()}.sqlite3`) },
    },
    {
      command: 'npm run preview',
      url: 'http://127.0.0.1:4173',
      reuseExistingServer: false,
      timeout: 30000,
    },
  ],
  projects: [{ name: 'chromium-preview', use: { ...devices['Desktop Chrome'] } }],
});
