import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readdirSync, statSync } from 'node:fs';
import path from 'node:path';

const execFileAsync = promisify(execFile);

export function newestSessionFolder(sessionsDir: string): string {
  const dirs = readdirSync(sessionsDir)
    .map((name) => path.join(sessionsDir, name))
    .filter((p) => statSync(p).isDirectory())
    .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs);
  if (!dirs[0]) throw new Error(`No session folders in ${sessionsDir}`);
  return dirs[0];
}

export async function checkSessionFolder(folder: string, repoRoot: string) {
  const script = path.join(repoRoot, 'apps/booth/tools/check_session.py');
  const python = process.env.BOOTH_PYTHON ?? 'python3';
  const { stdout, stderr } = await execFileAsync(python, [script, folder], { cwd: repoRoot });
  const output = `${stdout}${stderr}`;
  if (!output.includes('PASS')) {
    throw new Error(`check_session failed for ${folder}:\n${output}`);
  }
}