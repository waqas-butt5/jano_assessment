"""Check booth session folders against apps/booth/session.schema.json (standard library only).

Usage:
  python apps/booth/tools/check_session.py <session folder>
  python apps/booth/tools/check_session.py --all <SESSIONS_DIR>
Prints PASS or FAIL per session with the reasons, and exits 1 if any session fails.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')
TOKENISH = re.compile(r'(?i)(authorization|bearer\s+[a-z0-9._-]{8,}|sk-[a-z0-9]{16,}|api[_-]?key["\']?\s*[:=]\s*["\'][^"\']{8,})')
METRICS = {'bp_systolic', 'bp_diastolic', 'spo2', 'heart_rate', 'temperature_c', 'height_cm', 'weight_kg'}
TOP = ['schema_version', 'consultation_id', 'started_at', 'ended_at', 'end_state', 'app', 'ai', 'consent', 'patient',
       'initial_readings', 'turns', 'reading_requests', 'alerts', 'patient_summary', 'physician_summary', 'rating', 'errors']


def when(v):
    if not isinstance(v, str):
        return None
    try:
        t = datetime.fromisoformat(v.replace('Z', '+00:00'))
    except ValueError:
        return None
    return t if t.tzinfo else None


class Check:
    def __init__(self, folder):
        self.folder, self.problems = folder, []

    def bad(self, msg):
        self.problems.append(msg)

    def time(self, v, where, null_ok=False):
        if v is None and null_ok:
            return None
        t = when(v)
        if t is None:
            self.bad(f'{where}: not an ISO 8601 time with a time zone ({v!r})')
        return t

    def keys(self, obj, need, where):
        if not isinstance(obj, dict):
            self.bad(f'{where}: should be an object')
            return False
        missing = [k for k in need if k not in obj]
        if missing:
            self.bad(f'{where}: missing {", ".join(missing)}')
        return not missing

    def reading(self, r, where):
        if self.keys(r, ['metric', 'value', 'unit'], where):
            if r['metric'] not in METRICS:
                self.bad(f'{where}.metric: unknown metric {r["metric"]!r}')
            if not isinstance(r['value'], (int, float)) or isinstance(r['value'], bool):
                self.bad(f'{where}.value: should be a number')

    def spoken(self, a, where):
        if not self.keys(a, ['mode', 'stt_raw_text', 'sent_text', 'edited', 'audio_file', 'speech_language', 'sent_at'], where):
            return
        if a['mode'] not in ('voice', 'typed'):
            self.bad(f'{where}.mode: should be voice or typed')
        if not isinstance(a['sent_text'], str):
            self.bad(f'{where}.sent_text: should be text')
        if not isinstance(a['edited'], bool):
            self.bad(f'{where}.edited: should be true or false')
        elif isinstance(a['stt_raw_text'], str) and a['edited'] != (a['stt_raw_text'].strip() != (a['sent_text'] or '').strip()):
            self.bad(f'{where}.edited: doesn\'t match whether sent_text differs from stt_raw_text')
        self.time(a['sent_at'], where + '.sent_at')
        if a['mode'] == 'voice':
            if not a['audio_file']:
                self.bad(f'{where}: a voice answer needs audio_file')
        if a['audio_file']:
            p = self.folder / a['audio_file']
            if not p.is_file():
                self.bad(f'{where}.audio_file: {a["audio_file"]} is missing')
            elif p.stat().st_size < 200:
                self.bad(f'{where}.audio_file: {a["audio_file"]} is nearly empty')

    def run(self):
        f = self.folder
        sj = f / 'session.json'
        if not sj.is_file():
            self.bad('session.json is missing')
            return self
        try:
            s = json.loads(sj.read_text(encoding='utf-8'))
        except ValueError as e:
            self.bad(f'session.json is not valid JSON ({e})')
            return self
        if not self.keys(s, TOP, 'session.json'):
            return self
        extra = set(s) - set(TOP)
        if extra:
            self.bad('session.json: unexpected fields ' + ', '.join(sorted(extra)))
        if s['schema_version'] != '1.0':
            self.bad('schema_version should be "1.0"')
        if not isinstance(s['consultation_id'], str) or not UUID.match(s['consultation_id']):
            self.bad('consultation_id: should be a lowercase UUID v4')
        elif not f.name.endswith(s['consultation_id']):
            self.bad('folder name should end with the consultation_id')
        start = self.time(s['started_at'], 'started_at')
        end = self.time(s['ended_at'], 'ended_at', null_ok=True)
        if start and end and end < start:
            self.bad('ended_at is before started_at')
        if s['end_state'] not in ('in_progress', 'completed', 'alert', 'stopped', 'error'):
            self.bad('end_state: unknown value')
        if s['end_state'] != 'in_progress' and s['ended_at'] is None:
            self.bad('ended_at is empty but the session has ended')
        self.keys(s['app'], ['name', 'version'], 'app')
        if self.keys(s['ai'], ['base_url', 'mode', 'profile'], 'ai') and s['ai']['mode'] not in ('demo', 'model'):
            self.bad('ai.mode: should be demo or model')
        c = s['consent']
        if self.keys(c, ['ai_conversation', 'audio_recording', 'confirmed_by', 'confirmed_at'], 'consent'):
            if c['ai_conversation'] is not True:
                self.bad('consent.ai_conversation must be true: no session without consent')
            ct = self.time(c['confirmed_at'], 'consent.confirmed_at')
            if ct and start and ct > start:
                self.bad('consent was confirmed after the session started')
        p = s['patient']
        if self.keys(p, ['age', 'sex', 'pregnancy_status'], 'patient'):
            if set(p) - {'age', 'sex', 'pregnancy_status'}:
                self.bad('patient: only age, sex and pregnancy_status are allowed (no names or IDs)')
            if not isinstance(p['age'], int) or isinstance(p['age'], bool) or not 0 <= p['age'] <= 130:
                self.bad('patient.age: should be a whole number 0 to 130')
            if p['sex'] not in ('F', 'M', 'other', 'unknown'):
                self.bad('patient.sex: should be F, M, other or unknown')
            if p['pregnancy_status'] not in ('not_pregnant', 'pregnant', 'not_applicable', 'prefer_not_to_say'):
                self.bad('patient.pregnancy_status: unknown value')
            if p['sex'] == 'M' and p['pregnancy_status'] != 'not_applicable':
                self.bad('patient.pregnancy_status: must be not_applicable when sex is M')
        for i, r in enumerate(s['initial_readings'] or []):
            self.reading(r, f'initial_readings[{i}]')
        last = start
        for i, t in enumerate(s['turns'] or []):
            w = f'turns[{i}]'
            if not self.keys(t, ['index', 'question_id', 'question_text', 'asked_at', 'answer'], w):
                continue
            if t['index'] != i + 1:
                self.bad(f'{w}.index: should be {i + 1}')
            at = self.time(t['asked_at'], w + '.asked_at')
            if at and last and at < last:
                self.bad(f'{w}.asked_at: earlier than the step before it')
            last = at or last
            if t['answer'] is not None:
                self.spoken(t['answer'], w + '.answer')
                last = when(t['answer'].get('sent_at')) or last
            elif i != len(s['turns']) - 1:
                self.bad(f'{w}: only the last turn may be unanswered')
        for i, r in enumerate(s['reading_requests'] or []):
            w = f'reading_requests[{i}]'
            if self.keys(r, ['request_id', 'requested_at', 'reason', 'metrics', 'outcome', 'submitted', 'failure_reason', 'submitted_at'], w):
                self.time(r['requested_at'], w + '.requested_at')
                if r['outcome'] not in ('completed', 'not_completed', 'pending'):
                    self.bad(f'{w}.outcome: unknown value')
                if r['outcome'] == 'not_completed' and not r['failure_reason']:
                    self.bad(f'{w}: not_completed needs a failure_reason')
                for j, m in enumerate(r['submitted'] or []):
                    self.reading(m, f'{w}.submitted[{j}]')
                    if isinstance(m, dict) and m.get('value') == 0:
                        self.bad(f'{w}.submitted[{j}]: a reading of 0 (leave missing readings out instead)')
        for i, a in enumerate(s['alerts'] or []):
            if self.keys(a, ['at', 'level', 'reason'], f'alerts[{i}]'):
                self.time(a['at'], f'alerts[{i}].at')
        if s['end_state'] == 'alert' and not s['alerts']:
            self.bad('end_state is alert but alerts is empty')
        ps = s['patient_summary']
        if self.keys(ps, ['versions', 'replies', 'confirmed_at'], 'patient_summary'):
            for i, v in enumerate(ps['versions'] or []):
                if self.keys(v, ['summary_id', 'version', 'received_at', 'text'], f'patient_summary.versions[{i}]'):
                    self.time(v['received_at'], f'patient_summary.versions[{i}].received_at')
            for i, r in enumerate(ps['replies'] or []):
                self.spoken(r, f'patient_summary.replies[{i}]')
                if isinstance(r, dict) and 'summary_version' not in r:
                    self.bad(f'patient_summary.replies[{i}]: missing summary_version')
            self.time(ps['confirmed_at'], 'patient_summary.confirmed_at', null_ok=True)
        phs = s['physician_summary']
        if phs is not None and self.keys(phs, ['received_at', 'text'], 'physician_summary'):
            self.time(phs['received_at'], 'physician_summary.received_at')
            if not str(phs['text']).strip():
                self.bad('physician_summary.text is empty')
        if s['end_state'] in ('completed', 'alert') and phs is None:
            self.bad(f'end_state is {s["end_state"]} but physician_summary is empty')
        rt = s['rating']
        if rt is None and s['end_state'] in ('completed', 'alert'):
            self.bad('rating is empty: every session that reaches a doctor summary needs the doctor\'s rating')
        if rt is not None and self.keys(rt, ['accuracy', 'missing', 'wrong', 'notes', 'rated_at'], 'rating'):
            if rt['accuracy'] not in (1, 2, 3, 4, 5):
                self.bad('rating.accuracy: should be 1 to 5')
            self.time(rt['rated_at'], 'rating.rated_at')
        for i, e in enumerate(s['errors'] or []):
            self.keys(e, ['at', 'where', 'message'], f'errors[{i}]')
        log = f / 'api-log.jsonl'
        if not log.is_file():
            self.bad('api-log.jsonl is missing')
        else:
            lines = [l for l in log.read_text(encoding='utf-8').splitlines() if l.strip()]
            for n, line in enumerate(lines, 1):
                try:
                    entry = json.loads(line)
                except ValueError:
                    self.bad(f'api-log.jsonl line {n}: not valid JSON')
                    continue
                if not isinstance(entry, dict) or not {'at', 'method', 'path', 'status'} <= set(entry):
                    self.bad(f'api-log.jsonl line {n}: needs at, method, path and status')
            posts = sum(1 for l in lines if '"/v1/consultations/' in l and '/messages' in l and '"POST"' in l)
            answered = sum(1 for t in s['turns'] or [] if isinstance(t, dict) and t.get('answer'))
            if posts < answered:
                self.bad(f'api-log.jsonl has {posts} answer calls but session.json has {answered} answers')
        for p in f.rglob('*'):
            if p.is_file() and p.suffix in ('.json', '.jsonl', '.md', '.txt'):
                if TOKENISH.search(p.read_text(encoding='utf-8', errors='ignore')):
                    self.bad(f'{p.relative_to(f)}: contains an Authorization header or something that looks like a key')
        return self


def main(argv):
    if len(argv) == 2 and argv[0] == '--all':
        root = Path(argv[1]).expanduser()
        folders = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(('_', '.')))
    elif len(argv) == 1:
        folders = [Path(argv[0]).expanduser()]
    else:
        print(__doc__)
        return 2
    if not folders:
        print('No session folders found.')
        return 1
    failed = 0
    for folder in folders:
        c = Check(folder).run()
        if c.problems:
            failed += 1
            print(f'FAIL  {folder.name}')
            for msg in c.problems:
                print('      - ' + msg)
        else:
            print(f'PASS  {folder.name}')
    print(f'\n{len(folders) - failed} of {len(folders)} sessions pass.')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
