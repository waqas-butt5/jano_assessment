"""Start the AI team's intake service for the booth app, in demo or real-model mode.

Usage (from anywhere):  python apps/booth/tools/run_ai.py
Reads apps/booth/booth.env (or booth.env.example). The first run creates a virtual environment in
apps/booth/.ai-venv and installs the tested package versions. The AI service's own database and logs
go to <SESSIONS_DIR>/_ai/. Press Ctrl+C to stop. Standard library only; the AI code is not changed.
"""
import hashlib
import os
import socket
import subprocess
import sys
import time
import venv
from pathlib import Path
from urllib.parse import urlparse

TOOLS = Path(__file__).resolve().parent
BOOTH = TOOLS.parent
ROOT = BOOTH.parents[1]
VENV = BOOTH / '.ai-venv'
LOCK = TOOLS / 'requirements-ai.lock.txt'


def say(text=''):
    print('[run_ai] ' + text if text else '', flush=True)


def stop(text):
    say('PROBLEM: ' + text)
    sys.exit(1)


def settings():
    path = BOOTH / 'booth.env'
    if not path.is_file():
        path = BOOTH / 'booth.env.example'
    values = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, _, value = line.partition('=')
            values[key.strip()] = value.strip().strip('"\'')
    values.update({k: v for k, v in os.environ.items() if k in values})  # environment overrides the file
    return path, values


def python():
    return VENV / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def install():
    want = hashlib.sha256(LOCK.read_bytes()).hexdigest()
    stamp = VENV / '.installed'
    if python().is_file() and stamp.is_file() and stamp.read_text() == want:
        return
    say('First run: installing the AI service packages (a few minutes, needs internet).')
    if not python().is_file():
        venv.EnvBuilder(with_pip=True).create(VENV)
    if subprocess.call([str(python()), '-m', 'pip', 'install', '-q', '--disable-pip-version-check', '-r', str(LOCK)]) != 0:
        stop('Package install failed. Check the internet connection and try again.')
    stamp.write_text(want)


def port_free(port):
    with socket.socket() as s:
        return s.connect_ex(('127.0.0.1', port)) != 0


def main():
    if sys.version_info < (3, 10):
        stop('Python 3.11 or newer is needed.')
    path, cfg = settings()
    url = urlparse(cfg.get('AI_BASE_URL') or 'http://127.0.0.1:8000')
    if url.hostname not in ('127.0.0.1', 'localhost'):
        stop('AI_BASE_URL points to another computer (%s); run_ai.py only starts a local service.' % url.hostname)
    port = url.port or 8000
    mode = (cfg.get('BOOTH_AI_MODE') or 'demo').lower()
    sessions = Path(cfg.get('SESSIONS_DIR') or Path.home() / 'JanoBoothSessions').expanduser()
    data = sessions / '_ai'
    (data / 'logs').mkdir(parents=True, exist_ok=True)
    if not port_free(port):
        stop('Port %d is already in use. Is the AI service already running? Close it, or change AI_BASE_URL.' % port)
    install()
    cmd = [str(python()), '-m', 'demo.run', '--host', '127.0.0.1', '--port', str(port), '--backend-port', str(port + 1),
           '--database-path', str(data / 'ai-sessions.sqlite3')]
    if mode == 'model':
        profile = cfg.get('BOOTH_AI_PROFILE') or ''
        if not (ROOT / 'model_profiles' / (profile + '.env')).is_file():
            stop('Model mode needs model_profiles/%s.env (from the AI team). Or set BOOTH_AI_MODE=demo.' % profile)
        cmd += ['--engine', 'model', '--interview-profile', profile]
        say('Mode: REAL MODEL (%s)' % profile)
    elif mode == 'demo':
        cmd += ['--engine', 'demo']
        say('Mode: DEMO (scripted answers, no key)')
    else:
        stop('BOOTH_AI_MODE must be demo or model, not %r.' % mode)
    say('Settings: ' + str(path))
    say('AI service: http://127.0.0.1:%d   (Test lab page: /testing)' % port)
    say('AI database and logs: ' + str(data))
    env = dict(os.environ, LOG_FILE=str(data / 'logs' / 'service.jsonl'))
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env)
    try:
        for _ in range(240):
            if proc.poll() is not None:
                stop('The AI service stopped while starting. See the messages above.')
            if not port_free(port):
                say('READY')
                break
            time.sleep(0.5)
        sys.exit(proc.wait())
    except KeyboardInterrupt:
        proc.terminate()


if __name__ == '__main__':
    main()
