"""Start two temporary HTTP services, verify requests and background work, then clean up."""
import os
import sqlite3
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import httpx


# 功能：启动临时服务并执行真实请求联调，同时确认通知队列已收到有效回执。
def main():
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, DEMO_MODE='true', AI_SERVICE_TOKEN='local-ai-demo-token',
               BACKEND_SERVICE_TOKEN='local-backend-demo-token', BACKEND_BASE_URL='http://127.0.0.1:18001',
               AI_BASE_URL='http://127.0.0.1:18000')
    processes = []
    with tempfile.TemporaryDirectory() as tmp:
        env['DATABASE_PATH'] = tmp + '/smoke.sqlite3'
        with open(tmp + '/server.log', 'w+') as log:
            try:
                for module, port, extra in [('demo.mock_backend:app', '18001', []),
                                             ('demo.app:create_app', '18000', ['--factory'])]:
                    processes.append(subprocess.Popen([sys.executable, '-m', 'uvicorn', module, '--host',
                                     '127.0.0.1', '--port', port] + extra, cwd=root, env=env, stdout=log, stderr=log))
                for attempt in range(50):
                    if any(process.poll() is not None for process in processes):
                        raise RuntimeError('A temporary service failed to start.')
                    try:
                        if httpx.get(env['AI_BASE_URL'] + '/health').status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.1)
                result = subprocess.run([sys.executable, '-m', 'tests.support.demo_client'], cwd=root, env=env,
                                        capture_output=True, text=True, timeout=30)
                print(result.stdout)
                if result.returncode:
                    raise RuntimeError(result.stderr)
                for attempt in range(30):
                    with sqlite3.connect(env['DATABASE_PATH']) as db:
                        total, pending = db.execute('SELECT COUNT(*), SUM(CASE WHEN delivered=0 THEN 1 ELSE 0 END) FROM outbox').fetchone()
                    if total and pending == 0:
                        break
                    time.sleep(0.1)
                if not total or pending:
                    raise RuntimeError('Notifications were visible but not acknowledged in the outbox.')
                print('Notification acknowledgements verified.')
            except Exception:
                log.seek(0)
                print(log.read())
                raise
            finally:
                for process in processes:
                    process.terminate()
                for process in processes:
                    process.wait(timeout=10)


if __name__ == '__main__':
    main()
