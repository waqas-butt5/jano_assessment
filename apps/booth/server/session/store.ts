import { appendFileSync, mkdirSync, readdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { DEFAULT_SPEECH_LANGUAGE } from '@/constants';
import type { CallLog, LiveState, SessionFile } from '@/types';
import { validateVoiceClipSize } from '@/validations';
import { emptyLive } from './types.js';

export function folderStamp(date: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())}_${p(date.getHours())}${p(date.getMinutes())}${p(date.getSeconds())}`;
}

export function createSessionDir(sessionsDir: string, consultationId: string, when: Date): string {
  const folder = path.join(sessionsDir, `${folderStamp(when)}_${consultationId}`);
  mkdirSync(path.join(folder, 'audio'), { recursive: true });
  return folder;
}

export function writeSession(folder: string, session: SessionFile) {
  const tmp = path.join(folder, 'session.json.tmp');
  writeFileSync(tmp, JSON.stringify(session, null, 2));
  renameSync(tmp, path.join(folder, 'session.json'));
}

export function readSession(folder: string): SessionFile {
  return JSON.parse(readFileSync(path.join(folder, 'session.json'), 'utf8')) as SessionFile;
}

export function writeLive(folder: string, live: LiveState) {
  writeFileSync(path.join(folder, 'live.json'), JSON.stringify(live, null, 2));
}

export function readLive(folder: string): LiveState {
  try {
    return JSON.parse(readFileSync(path.join(folder, 'live.json'), 'utf8')) as LiveState;
  } catch {
    return emptyLive(DEFAULT_SPEECH_LANGUAGE);
  }
}

export function appendLog(folder: string, entry: CallLog) {
  appendFileSync(path.join(folder, 'api-log.jsonl'), JSON.stringify(entry) + '\n');
}

export function writeAudio(folder: string, relativePath: string, bytes: Buffer) {
  const voiceError = validateVoiceClipSize(bytes.length);
  if (voiceError) throw new Error(voiceError);
  const target = path.join(folder, relativePath);
  mkdirSync(path.dirname(target), { recursive: true });
  writeFileSync(target, bytes);
}

function sessionDirs(sessionsDir: string): string[] {
  try {
    return readdirSync(sessionsDir)
      .filter(name => name && !name.startsWith('.') && !name.startsWith('_'))
      .map(name => path.join(sessionsDir, name))
      .filter(folder => statSync(folder).isDirectory());
  } catch {
    return [];
  }
}

export function findInProgress(sessionsDir: string): { folder: string; session: SessionFile; live: LiveState } | null {
  const found = sessionDirs(sessionsDir)
    .map(folder => {
      try {
        return { folder, session: readSession(folder), live: readLive(folder) };
      } catch {
        return null;
      }
    })
    .filter((item): item is { folder: string; session: SessionFile; live: LiveState } => item !== null && item.session.end_state === 'in_progress')
    .sort((a, b) => a.session.started_at < b.session.started_at ? 1 : -1);
  return found[0] ?? null;
}

export function findByConsultation(sessionsDir: string, consultationId: string): { folder: string; session: SessionFile; live: LiveState } | null {
  const folder = sessionDirs(sessionsDir).find(item => path.basename(item).endsWith(consultationId));
  if (!folder) return null;
  return { folder, session: readSession(folder), live: readLive(folder) };
}