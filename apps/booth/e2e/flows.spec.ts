import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test } from './fixtures';
import { checkSessionFolder, newestSessionFolder } from './helpers/check-session';
import { runFlowScenario } from './helpers/run-scenario';
import { waitForNewSessionForm } from './helpers/wait-session';
import { FLOW_SCENARIOS } from './scenarios/catalog';

const boothDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repoRoot = path.resolve(boothDir, '../..');
const sessionsDir = path.join(boothDir, '.e2e-sessions');

for (const scenario of FLOW_SCENARIOS) {
  test(`flow: ${scenario.id} — ${scenario.title}`, async ({ page, consoleErrors }) => {
    await runFlowScenario(page, scenario);

    if (scenario.expect.endState === 'completed') {
      await waitForNewSessionForm(page);
      if (scenario.expect.headerNotice) {
        await expect(page.getByText(scenario.expect.headerNotice)).toBeVisible();
      }
    }

    if (scenario.validateSession) {
      const folder = newestSessionFolder(sessionsDir);
      await checkSessionFolder(folder, repoRoot);
    }

    const ignored = consoleErrors.filter(
      (line) =>
        !line.includes('favicon.ico') &&
        !line.includes('Download the React DevTools') &&
        !line.includes('status of 409'),
    );
    expect(ignored, `Unexpected browser console errors:\n${ignored.join('\n')}`).toEqual([]);
  });
}