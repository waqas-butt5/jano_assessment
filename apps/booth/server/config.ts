import { readFileSync } from 'node:fs';
import path from 'node:path';
import { BOOTH_ENV_DEFAULTS, VALIDATION_MESSAGES } from '@/constants';
import type { BoothConfig } from '@/types';
import { validateAppPort, validateBoothMode } from '@/validations';

export type { BoothConfig };

export function parseBoothEnv(text: string, env: Record<string, string | undefined>, homeDir: string): BoothConfig {
  const file: Record<string, string> = {};
  for (const line of text.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#') || !trimmed.includes('=')) continue;
    const eq = trimmed.indexOf('=');
    file[trimmed.slice(0, eq).trim()] = trimmed.slice(eq + 1).trim().replace(/^['"]|['"]$/g, '');
  }
  const pick = (key: string) => (env[key] !== undefined && env[key] !== '' ? env[key]! : file[key] ?? BOOTH_ENV_DEFAULTS[key] ?? '');
  const mode = pick('BOOTH_AI_MODE').toLowerCase();
  if (!validateBoothMode(mode)) throw new Error(VALIDATION_MESSAGES.BOOTH_AI_MODE_INVALID);
  const sessions = pick('SESSIONS_DIR');
  const port = Number(pick('APP_PORT'));
  if (!validateAppPort(port)) throw new Error(VALIDATION_MESSAGES.APP_PORT_INVALID);
  return {
    aiMode: mode,
    aiProfile: mode === 'model' ? pick('BOOTH_AI_PROFILE') : null,
    aiBaseUrl: pick('AI_BASE_URL').replace(/\/$/, ''),
    aiServiceToken: pick('AI_SERVICE_TOKEN'),
    appPort: port,
    sessionsDir: sessions || path.join(homeDir, 'JanoBoothSessions'),
  };
}

export function loadConfig(boothDir: string, env: Record<string, string | undefined> = process.env, homeDir = process.env.HOME || process.env.USERPROFILE || '/tmp'): BoothConfig {
  const text = readFileSync(path.join(boothDir, 'booth.env'), 'utf8');
  return parseBoothEnv(text, env, homeDir);
}