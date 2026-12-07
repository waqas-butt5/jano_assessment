"""Shared fake-backend HTTP fixture for core and manual UI regression tests."""
from fastapi.testclient import TestClient
import httpx
import pytest
from core.app.backend import BackendClient
from tests.support.context import complete_context
from demo.demo_engine import DemoEngine
from core.app.engine import new_id
from core.app.storage import Store
from demo.app import create_app
from demo.mock_backend import app as backend_app, contexts, notifications, data_lock

# 功能：构造或执行 lab 测试辅助步骤，供相邻断言复用。
@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv('BACKEND_SERVICE_TOKEN', 'backend-test-token')
    with data_lock:
        contexts.clear()
        notifications.clear()
    with TestClient(backend_app) as backend:
        # 功能：构造或执行 forward 测试辅助步骤，供相邻断言复用。
        def forward(request):
            result = backend.request(request.method, request.url.raw_path.decode(), content=request.content, headers=dict(request.headers))
            payload = result.json()
            if request.method == 'GET' and request.url.path.endswith('/context'):
                payload = complete_context(payload)
            return httpx.Response(result.status_code, json=payload)
        client = BackendClient('https://backend.test', 'backend-test-token', httpx.MockTransport(forward))
        app = create_app(Store(tmp_path / 'lab.sqlite3'), client, DemoEngine(), token='test-token', background=False, testing_ui=True)
        with TestClient(app) as ai:
            ai.headers['Authorization'] = 'Bearer test-token'
            backend.headers['Authorization'] = 'Bearer backend-test-token'
            yield ai, backend, app.state.service

