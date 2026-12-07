"""Per-key serialization and bounded concurrent model calls within one process."""
from contextlib import contextmanager
from threading import BoundedSemaphore, Lock

from .contract import APIError


class KeyedLocks:
    # 功能：创建按业务键划分的锁表，不为不同会话设置全局等待锁。
    def __init__(self):
        self.guard = Lock()
        self.entries = {}

    # 功能：只锁定指定业务键，串行处理同一会话或重试请求，使用结束后回收锁。
    @contextmanager
    def hold(self, key, blocking=True):
        with self.guard:
            entry = self.entries.setdefault(key, {'lock': Lock(), 'users': 0})
            entry['users'] += 1
        acquired = False
        try:
            acquired = entry['lock'].acquire(blocking=blocking)
            yield acquired
        finally:
            if acquired:
                entry['lock'].release()
            with self.guard:
                entry['users'] -= 1
                if entry['users'] == 0:
                    del self.entries[key]


class ModelGate:
    # 功能：设置模型并发上限和等待时间，保护供应商额度。
    def __init__(self, limit=8, queue_timeout=5):
        if limit < 1 or queue_timeout < 0:
            raise ValueError('Model concurrency must be positive and queue timeout must be nonnegative.')
        self.slots = BoundedSemaphore(limit)
        self.queue_timeout = queue_timeout

    # 功能：申请模型并发名额，调用结束或异常时释放名额，超时则返回可重试错误。
    @contextmanager
    def call(self):
        if not self.slots.acquire(timeout=self.queue_timeout):
            raise APIError(429, 'MODEL_CAPACITY_EXCEEDED', 'Model capacity is currently full. Retry later.')
        try:
            yield
        finally:
            self.slots.release()
