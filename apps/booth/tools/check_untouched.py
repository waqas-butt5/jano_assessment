"""Check that nothing outside apps/booth/ differs from the AI team's snapshot.

Usage:  python apps/booth/tools/check_untouched.py
Compares every file against apps/booth/tools/AI_SNAPSHOT.sha256. Allowed: files inside apps/booth/,
model key files (model_profiles/*.env), and caches (__pycache__, .pytest_cache, .git). Exits 1 on any change.
"""
import hashlib
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[2]
SKIP_DIRS = {'.git', '__pycache__', '.pytest_cache', 'logs', 'node_modules', '.venv', '.idea', '.vscode'}


def ignored(rel):
    parts = rel.split('/')
    if parts[0] == 'apps' and len(parts) > 1 and parts[1] == 'booth':
        return True
    if any(p in SKIP_DIRS for p in parts):
        return True
    if rel.startswith('model_profiles/') and rel.endswith('.env'):
        return True
    return parts[-1] in ('.DS_Store', 'Thumbs.db') or rel.endswith('.pyc')


def current():
    out = {}
    for p in sorted(ROOT.rglob('*')):
        if p.is_file():
            rel = p.relative_to(ROOT).as_posix()
            if not ignored(rel):
                out[rel] = hashlib.sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
    return out


def main():
    if '--write' in sys.argv:  # used once by Jano to create the snapshot
        (TOOLS / 'AI_SNAPSHOT.sha256').write_text(''.join(f'{h}  {r}\n' for r, h in current().items()))
        print('Snapshot written.')
        return 0
    expected = {}
    for line in (TOOLS / 'AI_SNAPSHOT.sha256').read_text().splitlines():
        h, _, rel = line.partition('  ')
        expected[rel] = h
    now = current()
    changed = sorted(r for r in expected if r in now and now[r] != expected[r])
    missing = sorted(r for r in expected if r not in now)
    added = sorted(r for r in now if r not in expected)
    if not (changed or missing or added):
        print('AI team files unchanged (%d files checked).' % len(expected))
        return 0
    print('CHANGES OUTSIDE apps/booth/ (not allowed):')
    for label, items in (('changed', changed), ('missing', missing), ('added', added)):
        for r in items:
            print(f'  {label:8} {r}')
    return 1


if __name__ == '__main__':
    sys.exit(main())
