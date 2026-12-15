import path from 'node:path'

import { defineConfig } from '@playwright/test'

// End-to-end tests run their own API and web server against a dedicated database,
// which is wiped and re-seeded on every run. Ports differ from the dev servers.
// Email goes to the mail catcher and single sign-on to the local provider, both
// started by `docker compose up -d`.
const API_PORT = 8001
const WEB_PORT = 5174
const DATABASE = 'localhost:5434/gobernar360_e2e'

export const backendEnv = {
  GOBERNAR360_DATABASE_URL: `postgresql+psycopg://gobernar360_app:gobernar360_app@${DATABASE}`,
  GOBERNAR360_ADMIN_DATABASE_URL: `postgresql+psycopg://gobernar360:gobernar360@${DATABASE}`,
  // Links in emails lead to this test run's web server.
  GOBERNAR360_APP_URL: `http://localhost:${WEB_PORT}`,
  GOBERNAR360_SMTP_HOST: 'localhost',
  GOBERNAR360_SMTP_PORT: '1025',
  GOBERNAR360_OIDC_ISSUER: 'http://localhost:5556',
  GOBERNAR360_OIDC_CLIENT_ID: 'gobernar360',
  GOBERNAR360_OIDC_CLIENT_SECRET: 'gobernar360-dev-secret',
  // Notices to residents go to a file instead of CiDi. The key is of these tests alone.
  GOBERNAR360_CIDI_MODE: 'fake',
  GOBERNAR360_CIDI_FAKE_INBOX: path.resolve(import.meta.dirname, 'test-results/cidi-inbox.jsonl'),
  GOBERNAR360_SECRETS_KEY: 'ZTJlLW9ubHkta2V5LWUyZS1vbmx5LWtleS1lMmUtMDE=',
  // Map layers come from the IDECOR answers saved for Noetinger, not from the network.
  GOBERNAR360_IDECOR_MODE: 'fake',
  // The assistant answers with canned text instead of asking a provider.
  GOBERNAR360_AI_MODE: 'fake',
  GOBERNAR360_PUBLIC_DATABASE_URL: `postgresql+psycopg://gobernar360_public:gobernar360_public@${DATABASE}`,
}

export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/global-setup.ts',
  // Tests share one seeded database and some of them change it.
  workers: 1,
  fullyParallel: false,
  reporter: 'list',
  use: { baseURL: `http://localhost:${WEB_PORT}`, trace: 'retain-on-failure' },
  webServer: [
    {
      command: `uv run uvicorn gobernar360.main:create_app --factory --port ${API_PORT}`,
      cwd: '../backend',
      env: backendEnv,
      url: `http://localhost:${API_PORT}/api/health`,
      reuseExistingServer: false,
    },
    {
      command: `npm run dev -- --port ${WEB_PORT}`,
      env: {
        GOBERNAR360_API_URL: `http://localhost:${API_PORT}`,
        // `npm run dev` can be running meanwhile.
        GOBERNAR360_VITE_CACHE: 'node_modules/.vite-e2e',
      },
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
    },
  ],
})
