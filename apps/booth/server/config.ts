import { readFileSync } from 'node:fs';
import path from 'node:path';

export type BoothConfig = {
  aiMode: 'demo' | 'model';
  aiProfile: string | null;
  aiBaseUrl: string;
  aiServiceToken: string;
  appPort: number;
  sessionsDir: string;
};

const DEFAULTS: Record<string, string> = {
  BOOTH_AI_MODE: 'demo',
  BOOTH_AI_PROFILE: 'glm-flashx',
  AI_BASE_URL: 'http://127.0.0.1:8000',
  AI_SERVICE_TOKEN: '',
  APP_PORT: '3000',
  SESSIONS_DIR: '',
};

export function parseBoothEnv(text: string, env: NodeJS.ProcessEnv, homeDir: string): BoothConfig {
  const file: Record<string, string> = {};
  for (const line of text.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#') || !trimmed.includes('=')) continue;
    const eq = trimmed.indexOf('=');
    file[trimmed.slice(0, eq).trim()] = trimmed.slice(eq + 1).trim().replace(/^['"]|['"]$/g, '');
  }
  const pick = (key: string) => (env[key] !== undefined && env[key] !== '' ? env[key]! : file[key] ?? DEFAULTS[key] ?? '');
  const mode = pick('BOOTH_AI_MODE').toLowerCase();
  if (mode !== 'demo' && mode !== 'model') throw new Error('BOOTH_AI_MODE must be demo or model');
  const sessions = pick('SESSIONS_DIR');
  const port = Number(pick('APP_PORT'));
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('APP_PORT must be a port number');
  return {
    aiMode: mode,
    aiProfile: mode === 'model' ? pick('BOOTH_AI_PROFILE') : null,
    aiBaseUrl: pick('AI_BASE_URL').replace(/\/$/, ''),
    aiServiceToken: pick('AI_SERVICE_TOKEN'),
    appPort: port,
    sessionsDir: sessions || path.join(homeDir, 'JanoBoothSessions'),
  };
}

export function loadConfig(boothDir: string, env: NodeJS.ProcessEnv = process.env, homeDir = process.env.HOME || process.env.USERPROFILE || '/tmp'): BoothConfig {
  const text = readFileSync(path.join(boothDir, 'booth.env'), 'utf8');
  return parseBoothEnv(text, env, homeDir);
}