"""Verify that production can run without optional tooling directories."""
import ast
from pathlib import Path
import shutil
import subprocess
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]


# 功能：验证核心代码不导入模拟患者、测试或维护模块，防止重新引入反向依赖。
def test_core_does_not_import_optional_tools():
    forbidden = {'ai_patient', 'demo', 'tests', 'testing', 'maintenance', 'simulation', 'examples'}
    for path in (PROJECT_ROOT / 'core').rglob('*.py'):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                assert not any(alias.name.split('.')[0] in forbidden for alias in node.names), path
            if isinstance(node, ast.ImportFrom) and node.module and not node.level:
                assert node.module.split('.')[0] not in forbidden, path


# 功能：只复制核心到独立临时目录，验证正式引擎、提示词、规则和 HTTP 应用可独立装配。
def test_core_runs_without_test_or_patient_packages(tmp_path):
    shutil.copytree(PROJECT_ROOT / 'core', tmp_path / 'core',
                    ignore=shutil.ignore_patterns('.env', '__pycache__', '*.sqlite3*', '.DS_Store'))
    script = '''
import sys
from fastapi.testclient import TestClient
from core.app.backend import BackendClient
from core.app.main import create_app
from core.app.interview_engine import InterviewEngine
from core.app.storage import Store
from core.interview.config import Settings
engine = InterviewEngine(llm=object(), settings=Settings(_env_file=None))
backend = BackendClient('https://backend.invalid', 'test-token')
app = create_app(store=Store('standalone.sqlite3'), backend=backend, engine=engine,
                 token='test-token', background=False)
with TestClient(app) as client:
    assert client.get('/health').json()['engine'] == 'InterviewEngine'
    assert client.get('/openapi.json').status_code == 200
    assert client.get('/testing').status_code == 404
assert not any(name.split('.')[0] in {'demo', 'tests', 'testing', 'ai_patient', 'maintenance'} for name in sys.modules)
'''
    result = subprocess.run([sys.executable, '-c', script], cwd=tmp_path,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
