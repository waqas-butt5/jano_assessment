"""Structured operational logs and per-consultation in-process activity tracking."""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
from threading import Lock
import time
from uuid import uuid4
from .telemetry import CURRENT_METRICS, OperationMetrics

LOGGER = logging.getLogger('consultation')
LOG_GUARD = Lock()
TRACE = ContextVar('consultation_trace', default=None)
CURRENT_ACTIVITY = ContextVar('consultation_activity', default=None)
UUID_PATTERN = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')


# 功能：生成统一的 UTC 日志时间，便于跨服务对齐事件。
def timestamp():
    return datetime.now(timezone.utc).isoformat()


# 功能：仅从合法路径编号提取问诊关联，并将路径规范化，避免记录查询参数或任意输入。
def request_identity(path):
    parts = path.strip('/').split('/')
    if len(parts) >= 3 and parts[:2] == ['v1', 'consultations']:
        cid = parts[2] if UUID_PATTERN.fullmatch(parts[2]) else None
        suffix = parts[3] if len(parts) == 4 and parts[3] in {
            'messages', 'measurements', 'status', 'runtime', 'physician_summary', 'summary-confirmations', 'close'} else None
        route = '/v1/consultations/{consultation_id}' + ('/' + suffix if suffix else '')
        return cid, route
    known = {'/health', '/docs', '/openapi.json', '/v1/consultations', '/testing',
             '/testing/config', '/testing/app.js', '/testing/styles.css',
             '/testing/api/consultations', '/testing/api/notifications'}
    return None, path if path in known else '/unmatched'


class JSONLogFormatter(logging.Formatter):
    # 功能：只序列化显式结构化事件，不输出异常原文、请求体或第三方响应。
    def format(self, record):
        return json.dumps(dict(timestamp=timestamp(), level=record.levelname,
                               **record.event_data), ensure_ascii=False, allow_nan=False)


class PrivateRotatingFileHandler(RotatingFileHandler):
    # 功能：轮转后创建的新日志仍使用仅当前用户可读写的权限。
    def _open(self):
        fd = os.open(self.baseFilename, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        return os.fdopen(fd, self.mode, encoding=self.encoding, errors=self.errors)


# 功能：配置带文件轮转的英文 JSON 行日志，同一进程重复创建应用时不重复安装处理器。
def configure_logging(path, max_bytes=10_000_000, backup_count=5):
    path = Path(path).resolve()
    with LOG_GUARD:
        if any(getattr(handler, 'baseFilename', None) == str(path) for handler in LOGGER.handlers):
            return
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        os.close(fd)
        path.chmod(0o600)
        for handler in list(LOGGER.handlers):
            LOGGER.removeHandler(handler)
            handler.close()
        handler = PrivateRotatingFileHandler(path, maxBytes=max_bytes, backupCount=backup_count, encoding='utf-8')
        handler.setFormatter(JSONLogFormatter())
        LOGGER.addHandler(handler)
        LOGGER.setLevel(logging.INFO)
        LOGGER.propagate = False


# 功能：写入不含患者内容的操作事件，并自动附加当前请求与问诊编号。
def log_event(event, level=logging.INFO, **fields):
    data = dict(TRACE.get() or {})
    data.update(fields)
    data['event'] = event
    LOGGER.log(level, event, extra={'event_data': data})


# 功能：更新当前操作的执行阶段，支持在线程池中查看模型等待和实际调用状态。
def set_stage(stage):
    current = CURRENT_ACTIVITY.get()
    if current:
        tracker, cid, operation_id = current
        with tracker.guard:
            tracker.entries[cid]['active'][operation_id]['stage'] = stage
        log_event('activity_stage', operation_id=operation_id, stage=stage)


class ActivityTracker:
    # 功能：初始化进程内活动表，不将患者文字和模型提示词放入运行状态。
    def __init__(self):
        self.guard = Lock()
        self.entries = {}

    # 功能：跟踪独立业务操作及失败结果，并在结束或异常时可靠清理忙碌状态。
    @contextmanager
    def operation(self, consultation_id, operation):
        operation_id = str(uuid4())
        started = time.perf_counter()
        trace = dict(TRACE.get() or {}, consultation_id=consultation_id)
        trace_token = TRACE.set(trace)
        activity_token = CURRENT_ACTIVITY.set((self, consultation_id, operation_id))
        metrics = OperationMetrics(operation_id, started)
        metrics_token = CURRENT_METRICS.set(metrics)
        item = dict(operation_id=operation_id, operation=operation, stage='starting',
                    request_id=trace.get('request_id'), started_at=timestamp())
        with self.guard:
            entry = self.entries.setdefault(consultation_id, {'active': {}, 'last_operation': None})
            entry['active'][operation_id] = item
        log_event('activity_started', **item)
        result = 'succeeded'
        error_code = None
        error_type = None
        try:
            yield metrics
        except BaseException as exc:
            result = 'failed'
            error_code = getattr(exc, 'code', 'INTERNAL_ERROR')
            error_type = type(exc).__name__
            raise
        finally:
            completed = dict(item, result=result, finished_at=timestamp(),
                             duration_ms=round((time.perf_counter() - started) * 1000, 2),
                             error_code=error_code, error_type=error_type)
            with self.guard:
                entry['active'].pop(operation_id, None)
                entry['last_operation'] = completed
            log_event('activity_finished', level=logging.WARNING if error_code else logging.INFO, **completed)
            CURRENT_ACTIVITY.reset(activity_token)
            CURRENT_METRICS.reset(metrics_token)
            TRACE.reset(trace_token)

    # 功能：返回指定问诊当前活动及最近操作结果，不把查询请求自身标记成业务忙碌。
    def snapshot(self, consultation_id):
        with self.guard:
            entry = deepcopy(self.entries.get(consultation_id, {'active': {}, 'last_operation': None}))
        return dict(busy=bool(entry['active']), active_operations=list(entry['active'].values()),
                    last_operation=entry['last_operation'], scope='current_process',
                    observed_at=timestamp())


# 功能：记录出站依赖调用的开始、结束、耗时和安全错误类型，不保存输入输出正文。
@contextmanager
def external_call(operation, **fields):
    started = time.perf_counter()
    call_id = str(uuid4())
    result = {'http_status': None}
    log_event('external_request_started', call_id=call_id, dependency=operation, **fields)
    error_type = None
    try:
        yield result
    except BaseException as exc:
        error_type = type(exc).__name__
        raise
    finally:
        log_event('external_request_finished', level=logging.WARNING if error_type else logging.INFO,
                  call_id=call_id, dependency=operation, result='failed' if error_type else 'succeeded',
                  error_type=error_type, duration_ms=round((time.perf_counter() - started) * 1000, 2),
                  **fields, **result)
