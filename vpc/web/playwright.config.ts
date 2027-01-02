// The end-to-end run (tests.md 2): `node node_modules/.bin/playwright test [e2e/<file>]`. The page is built once
// (e2e/setup.ts); every test starts a stack and a Chrome of its own (e2e/world.ts). One worker: the stacks are heavy.
import { defineConfig } from '@playwright/test';

// Playwright empties its folder of results at the start, also under a run that goes on: whoever runs two at once gives
// each of them a name, VPC_E2E_RUN=<name>. Else it is test-results/, where `--last-failed` finds the last run.
const run = process.env.VPC_E2E_RUN;

export default defineConfig({
  testDir: 'e2e',
  testMatch: '*.spec.ts',
  outputDir: run ? `test-results/run-${run}` : 'test-results',
  globalSetup: './e2e/setup.ts',
  workers: 1,
  timeout: 120_000,
  reporter: [['list']],
  expect: { timeout: 10_000 },
  use: { actionTimeout: 10_000, screenshot: 'only-on-failure', trace: 'retain-on-failure' },
});
