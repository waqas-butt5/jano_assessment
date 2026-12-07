#!/usr/bin/env node
import { execSync, spawn } from 'node:child_process';
import { mkdirSync, rmSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const boothDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const sessionsDir = path.join(boothDir, '.e2e-sessions');

rmSync(sessionsDir, { recursive: true, force: true });
mkdirSync(sessionsDir, { recursive: true });

const childEnv = {
  ...process.env,
  SESSIONS_DIR: sessionsDir,
};

const children = [];

function spawnLogged(command, args, opts) {
  const child = spawn(command, args, { ...opts, stdio: ['ignore', 'pipe', 'pipe'] });
  children.push(child);
  child.stdout?.on('data', (chunk) => process.stdout.write(chunk));
  child.stderr?.on('data', (chunk) => process.stderr.write(chunk));
  child.on('exit', (code, signal) => {
    if (code !== 0 && code !== null) {
      console.error(`[e2e-webserver] ${command} exited with code ${code} signal ${signal}`);
    }
  });
  return child;
}

function resolvePython() {
  if (process.env.BOOTH_PYTHON) return process.env.BOOTH_PYTHON;
  for (const bin of ['python3.12', 'python3.11', 'python3']) {
    try {
      execSync(`command -v ${bin}`, { stdio: 'ignore' });
      return bin;
    } catch {
      // try next
    }
  }
  return 'python3';
}

const pythonBin = resolvePython();
const ai = spawnLogged(pythonBin, ['tools/run_ai.py'], { cwd: boothDir, env: childEnv });

async function waitForAiReady() {
  const deadline = Date.now() + 120_000;
  while (Date.now() < deadline) {
    if (!ai.killed && (await probe('http://127.0.0.1:8000/health'))) return;
    await sleep(400);
  }
  throw new Error('AI service did not become ready in time');
}

async function probe(url) {
  try {
    const res = await fetch(url, { signal: AbortSignal.timeout(2000) });
    return res.ok;
  } catch {
    return false;
  }
}

async function waitForBoothReady() {
  const port = childEnv.APP_PORT || '3000';
  const url = `http://127.0.0.1:${port}/api/health`;
  const deadline = Date.now() + 120_000;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url, { signal: AbortSignal.timeout(3000) });
      if (!res.ok) {
        await sleep(400);
        continue;
      }
      const body = await res.json();
      if (body.ai === 'up') return;
    } catch {
      // booth still booting
    }
    await sleep(500);
  }
  throw new Error('Booth /api/health did not report AI up');
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function shutdown() {
  for (const child of children) {
    child.kill('SIGTERM');
  }
  process.exit(0);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

await waitForAiReady();

const next = spawn('npm', ['run', 'dev'], {
  cwd: boothDir,
  env: childEnv,
  stdio: 'inherit',
  shell: true,
});
children.push(next);

await waitForBoothReady();
console.log('[e2e-webserver] Booth and AI are ready');

await new Promise(() => {});