import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { loadConfig, parseBoothEnv } from './config.js';

const sample = `
BOOTH_AI_MODE=demo
BOOTH_AI_PROFILE=glm-flashx
AI_BASE_URL=http://127.0.0.1:8000
AI_SERVICE_TOKEN=
APP_PORT=3000
SESSIONS_DIR=
`;

describe('parseBoothEnv', () => {
  it('uses the documented defaults and drops the profile in demo mode', () => {
    const cfg = parseBoothEnv(sample, {}, '/home/booth');
    expect(cfg).toEqual({
      aiMode: 'demo',
      aiProfile: null,
      aiBaseUrl: 'http://127.0.0.1:8000',
      aiServiceToken: '',
      appPort: 3000,
      sessionsDir: '/home/booth/JanoBoothSessions',
    });
  });

  it('lets the process environment override the file', () => {
    const cfg = parseBoothEnv(sample, { BOOTH_AI_MODE: 'model', APP_PORT: '4010', SESSIONS_DIR: '/tmp/sessions' }, '/home/booth');
    expect(cfg.aiMode).toBe('model');
    expect(cfg.aiProfile).toBe('glm-flashx');
    expect(cfg.appPort).toBe(4010);
    expect(cfg.sessionsDir).toBe('/tmp/sessions');
  });

  it('rejects an unknown mode', () => {
    expect(() => parseBoothEnv('BOOTH_AI_MODE=live\n', {}, '/home/booth')).toThrow(/demo or model/);
  });
});

describe('loadConfig', () => {
  it('reads booth.env from the booth directory', () => {
    const dir = mkdtempSync(path.join(tmpdir(), 'booth-env-'));
    writeFileSync(path.join(dir, 'booth.env'), 'BOOTH_AI_MODE=demo\nAI_SERVICE_TOKEN=secret-token\nSESSIONS_DIR=/tmp/s\n');
    const cfg = loadConfig(dir, {}, '/home/booth');
    expect(cfg.aiServiceToken).toBe('secret-token');
    expect(cfg.sessionsDir).toBe('/tmp/s');
  });
});