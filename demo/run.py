"""Run the local mock backend and AI service with the manual test page enabled."""
import argparse
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import webbrowser

import httpx
from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[1]

from core.app.config import ServiceSettings
from core.interview.config import get_settings


# 功能：在指定本机地址启动问诊服务，假后台仅监听回环，退出时清理进程。
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1', help='Specific local IPv4 address to bind the AI service.')
    parser.add_argument('--engine', choices=['demo', 'model'], default='demo')
    parser.add_argument(
        '--interview-profile',
        help=(
            'Model profile name from model_profiles, such as '
            'glm-flashx or qwen-flash. Valid only with --engine model.'
        ),
    )
    parser.add_argument('--local-text-rules', choices=['on', 'off'], default=None,
                        help='Enable/disable local text red-flag matching; numeric rules and model screening stay enabled.')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--backend-port', type=int, default=8001)
    parser.add_argument('--database-path', type=Path, default=PROJECT_ROOT / 'demo/data/test_lab.sqlite3',
                        help='SQLite database for this test service instance.')
    parser.add_argument('--open', action='store_true', help='Open the manual test page after startup.')
    args = parser.parse_args()
    try:
        address = IPv4Address(args.host)
        if address.is_unspecified or address.is_multicast:
            parser.error('Provide a specific local IPv4 address.')
    except ValueError:
        parser.error('Provide a valid local IPv4 address.')
    root = PROJECT_ROOT
    config = ServiceSettings()
    profile_values = {}
    if args.interview_profile:
        if args.engine != 'model':
            parser.error('--interview-profile requires --engine model.')
        normalized_name = args.interview_profile.replace('-', '').replace('_', '').replace('.', '')
        if not normalized_name.isalnum():
            parser.error('Invalid interview profile name.')
        profile_path = root / 'model_profiles' / (args.interview_profile + '.env')
        if not profile_path.is_file():
            parser.error('Interview profile not found: ' + str(profile_path))
        profile_values = {
            str(key): str(value)
            for key, value in dotenv_values(profile_path).items()
            if value is not None
        }
    for host, port in ((args.host, args.port), ('127.0.0.1', args.backend_port)):
        if not 1 <= port <= 65535:
            parser.error('Ports must be between 1 and 65535.')
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((host, port))
            except OSError:
                parser.error('Port ' + str(port) + ' is already in use. Choose another port.')
    if args.port == args.backend_port:
        parser.error('The two ports must be different.')
    env = dict(os.environ, DEMO_MODE='true' if args.engine == 'demo' else 'false', ENABLE_TEST_UI='true', LOCAL_TEST_NO_AUTH='true',
               LOCAL_TEST_NO_AUTH_HOSTS=json.dumps(['127.0.0.1', '::1', args.host]),
               AI_SERVICE_TOKEN=config.token('ai_service_token', 'local-ai-demo-token'),
               BACKEND_SERVICE_TOKEN=config.token('backend_service_token', 'local-backend-demo-token'),
               BACKEND_BASE_URL='http://127.0.0.1:' + str(args.backend_port))
    if args.interview_profile:
        env['INTERVIEW_PROFILE'] = args.interview_profile
    env.update(profile_values)
    env['DATABASE_PATH'] = str(args.database_path.expanduser().resolve())
    # 启动参数优先于进程环境和profile；该开关不改变任何模型或凭据配置。
    if args.local_text_rules is not None:
        env['ENABLE_LOCAL_TEXT_RULES'] = 'true' if args.local_text_rules == 'on' else 'false'
    elif 'ENABLE_LOCAL_TEXT_RULES' in os.environ:
        env['ENABLE_LOCAL_TEXT_RULES'] = os.environ['ENABLE_LOCAL_TEXT_RULES']
    elif 'ENABLE_LOCAL_TEXT_RULES' not in env:
        env['ENABLE_LOCAL_TEXT_RULES'] = str(get_settings().enable_local_text_rules).lower()
    Path(env['DATABASE_PATH']).parent.mkdir(parents=True, exist_ok=True)
    processes = []
    url = 'http://' + args.host + ':' + str(args.port)
    try:
        for module, host, port, extra in [('demo.mock_backend:app', '127.0.0.1', args.backend_port, []),
                                          ('demo.app:create_app', args.host, args.port, ['--factory'])]:
            processes.append(subprocess.Popen([sys.executable, '-m', 'uvicorn', module, '--host', host,
                                               '--port', str(port), '--no-proxy-headers'] + extra, cwd=root, env=env))
        ready = False
        for attempt in range(100):
            if any(process.poll() is not None for process in processes):
                raise RuntimeError('A test service stopped during startup. Check its configuration.')
            try:
                ai_ready = httpx.get(url + '/health', timeout=1, trust_env=False).status_code == 200
                backend_ready = httpx.get(env['BACKEND_BASE_URL'] + '/demo/notifications', timeout=1, trust_env=False,
                    headers={'Authorization': 'Bearer ' + env['BACKEND_SERVICE_TOKEN']}).status_code == 200
                if ai_ready and backend_ready:
                    ready = True
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        if not ready:
            raise RuntimeError('The test services did not become ready.')
        print('\nManual test page: ' + url + '/testing', flush=True)
        print('Local-machine testing: no browser token is required from the configured local addresses.', flush=True)
        print('Engine: ' + args.engine + '. Press Ctrl+C to stop both services.\n', flush=True)
        if args.interview_profile:
            print('Interview profile: ' + args.interview_profile + '.\n', flush=True)
        print('Local text rules: ' + env['ENABLE_LOCAL_TEXT_RULES'] + ' (numeric rules and model screening stay enabled).', flush=True)
        if args.open:
            webbrowser.open(url + '/testing')
        while all(process.poll() is None for process in processes):
            time.sleep(0.5)
        raise RuntimeError('A test service stopped unexpectedly.')
    except KeyboardInterrupt:
        print('\nStopping the test lab.', flush=True)
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == '__main__':
    main()
