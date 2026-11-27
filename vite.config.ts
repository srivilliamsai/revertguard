import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  preview: { port: 4173, strictPort: true },
  server: {
    port: 5187,
    strictPort: true,
    proxy: { '/api': 'http://127.0.0.1:8187' },
    watch: {
      ignored: [
        '**/.data/**',
        '**/.venv/**',
        '**/.agents/**',
        '**/artifacts/**',
        '**/.cache/**',
        '**/.tools/**',
        '**/.cloud-build/**',
        '**/cdk.out/**',
      ],
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['web/test/setup.ts'],
    include: ['web/**/*.test.{ts,tsx}'],
  },
});
