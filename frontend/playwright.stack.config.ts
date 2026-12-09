import { defineConfig } from '@playwright/test'

// Against an installation that is already running (deploy/test-stack.sh): nothing is started here.
export default defineConfig({
  testDir: './e2e-stack',
  workers: 1,
  fullyParallel: false,
  timeout: 120_000,
  reporter: 'list',
  use: {
    baseURL: process.env.STACK_URL ?? 'https://localhost',
    // The certificate of localhost is signed by the installation itself.
    ignoreHTTPSErrors: true,
    trace: 'retain-on-failure',
  },
})
