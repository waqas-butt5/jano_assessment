"""Retry durable outbox notifications independently of slow summary generation."""
import logging
import time
from .observability import log_event, set_stage

logger = logging.getLogger(__name__)


# 功能：完成一轮总结生成和通知投递，便于不依赖定时器的确定性测试。
def run_once(service):
    """Generate summaries and deliver notifications once for deterministic testing."""
    deliver_notifications(service)
    service.generate_summaries()
    deliver_notifications(service)


# 功能：按优先级投递待发送通知，成功确认送达，失败记录退避重试时间。
def deliver_notifications(service):
    with service.store.read() as db:
        rows = db.execute("SELECT * FROM outbox WHERE delivered=0 AND next_attempt<=? ORDER BY CASE WHEN endpoint='alerts' THEN 0 ELSE 1 END, rowid",
                          (time.time(),)).fetchall()
    for row in rows:
        try:
            with service.activities.operation(row['consultation_id'], 'notification'):
                set_stage('delivering_notification')
                service.backend.deliver(row)
        except Exception as exc:
            log_event('notification_retry_scheduled', level=logging.WARNING,
                      consultation_id=row['consultation_id'], notification_id=row['id'],
                      attempt=row['attempts'] + 1, error_type=type(exc).__name__)
            with service.store.transaction() as db:
                delay = min(300, 2 ** min(row['attempts'] + 1, 8))
                db.execute('UPDATE outbox SET attempts=attempts+1, next_attempt=? WHERE id=?',
                           (time.time() + delay, row['id']))
        else:
            with service.store.transaction() as db:
                db.execute('UPDATE outbox SET delivered=1 WHERE id=?', (row['id'],))
            log_event('notification_delivered', consultation_id=row['consultation_id'],
                      notification_id=row['id'], endpoint=row['endpoint'])
