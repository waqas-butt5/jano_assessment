"""Persist state, inputs, idempotent responses, and pending notifications in SQLite transactions."""
import json
import sqlite3
from contextlib import contextmanager


class Store:
    # 功能：创建本地会话、幂等请求和通知队列表。
    def __init__(self, path):
        self.path = str(path)
        with self.transaction() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS consultations (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS requests (
                    key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, status INTEGER NOT NULL, response TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS outbox (
                    id TEXT PRIMARY KEY, consultation_id TEXT NOT NULL, endpoint TEXT NOT NULL,
                    payload TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0,
                    attempts INTEGER NOT NULL DEFAULT 0, next_attempt REAL NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS internal_differential_snapshots (
                    id TEXT PRIMARY KEY, consultation_id TEXT NOT NULL,
                    patient_turn_count INTEGER NOT NULL, created_at TEXT NOT NULL,
                    input_json TEXT NOT NULL, result_json TEXT,
                    status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
                    claimed_at REAL, next_attempt REAL NOT NULL DEFAULT 0,
                    completed_at TEXT, error_type TEXT,
                    UNIQUE(consultation_id, patient_turn_count));
            ''')

    # 功能：提供短生命周期的只读数据库连接，不在等待模型期间持有写事务。
    @contextmanager
    def read(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    # 功能：开启短写事务，成功时整体提交，异常时整体回滚并关闭连接。
    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    # 功能：按问诊编号读取并反序列化持久化会话快照。
    def load(self, db, consultation_id):
        row = db.execute('SELECT data FROM consultations WHERE id=?', (consultation_id,)).fetchone()
        return json.loads(row['data']) if row else None

    # 功能：将当前会话状态或引擎快照序列化保存，供后续请求和重启恢复。
    def save(self, db, state):
        db.execute('INSERT OR REPLACE INTO consultations VALUES (?, ?)',
                   (state['consultation_id'], json.dumps(state, ensure_ascii=False)))

    # 功能：在本地会话副本上分配通知序号并校验载荷，等待事务提交。
    def prepare_notification(self, state, endpoint, payload, schema):
        from .contract import validate
        state['last_event_sequence'] += 1
        payload['sequence'] = state['last_event_sequence']
        validate(schema, payload, dependency=True)
        return dict(id=payload.get('event_id', payload.get('alert_id')),
                    consultation_id=state['consultation_id'], endpoint=endpoint,
                    payload=json.dumps(payload, ensure_ascii=False))

    # 功能：在业务事务中写入准备好的通知，避免已接收输入与通知不一致。
    def save_notifications(self, db, notifications):
        for notice in notifications:
            db.execute('INSERT INTO outbox (id, consultation_id, endpoint, payload) VALUES (?, ?, ?, ?)',
                       (notice['id'], notice['consultation_id'], notice['endpoint'], notice['payload']))

    # 功能：准备业务通知并写入当前事务，确保序号、状态与待发记录一致提交。
    def notify(self, db, state, endpoint, payload, schema):
        notice = self.prepare_notification(state, endpoint, payload, schema)
        self.save_notifications(db, [notice])

    # 功能：只通知患者可读文本及版本标识，并记录对应通知序号。
    def notify_patient_preview(self, db, state, preview, telemetry=None):
        payload = {key: preview[key] for key in (
            'event_id', 'summary_id', 'summary_version', 'generated_at', 'patient_confirmation_text')}
        if telemetry is not None:
            payload['telemetry'] = telemetry
        self.notify(db, state, 'summary-previews', payload, 'PatientSummaryPreview')
        preview['sequence'] = payload['sequence']
