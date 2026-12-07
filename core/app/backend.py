"""HTTP calls to the backend without exposing upstream error response contents."""
import httpx
from .contract import APIError, validate, prerequisite_issues, missing_prerequisites
from .observability import external_call


class BackendClient:
    # 功能：建立带服务认证和超时设置的后台请求客户端。
    def __init__(self, base_url, token, transport=None):
        self.client = httpx.Client(base_url=base_url, timeout=10, transport=transport,
                                   headers={'Authorization': 'Bearer ' + token})

    # 功能：取得指定问诊的授权背景，核对患者及问诊关联。
    def context(self, consultation_id):
        with external_call('backend_context', consultation_id=consultation_id, method='GET') as call:
            try:
                response = self.client.get('/ai/consultations/' + consultation_id + '/context')
                call['http_status'] = response.status_code
                if response.status_code in (403, 404):
                    raise APIError(response.status_code, 'CONTEXT_ACCESS_DENIED', 'The consultation context is not accessible.')
                response.raise_for_status()
                data = response.json()
                try:
                    validate('Context', data, dependency=True)
                except APIError:
                    issues = prerequisite_issues(data) if isinstance(data, dict) else []
                    if issues:
                        raise missing_prerequisites(issues)
                    raise
                if data['todays_visit']['consultation_id'] != consultation_id:
                    raise APIError(503, 'CONTEXT_MISMATCH', 'The consultation context has a different consultation ID.')
                # Older backends may omit the newly introduced document category.
                data.setdefault('documents', [])
                data['availability'].setdefault('documents', 'not_recorded')
                # Canonical visit label. Accept old backends without claiming that
                # every returning patient is attending a clinical follow-up.
                for visit in [data['todays_visit']] + data.get('recent_consultations', []):
                    if visit.get('visit_type') == 'follow_up':
                        visit['visit_type'] = 'returning'
                return data
            except (httpx.HTTPError, ValueError) as exc:
                raise APIError(503, 'BACKEND_UNAVAILABLE', 'The context service is temporarily unavailable.') from exc

    # 功能：向后台发送已持久化通知，校验状态码、回执格式和通知编号。
    def deliver(self, row):
        with external_call('backend_notification', consultation_id=row['consultation_id'], notification_id=row['id'], endpoint=row['endpoint'], method='POST') as call:
            import json
            payload = json.loads(row['payload'])
            response = self.client.post('/ai/consultations/' + row['consultation_id'] + '/' + row['endpoint'],
                                        json=payload, headers={'X-Request-ID': row['id'], 'Idempotency-Key': row['id']})
            call['http_status'] = response.status_code
            if response.status_code != 202:
                raise APIError(503, 'DELIVERY_FAILED', 'The backend did not acknowledge the notification.')
            receipt = response.json()
            validate('CloseReceipt' if row['endpoint'] == 'close' else 'Receipt', receipt, dependency=True)
            if receipt['event_id'] != row['id']:
                raise APIError(503, 'RECEIPT_MISMATCH', 'The notification receipt ID does not match.')

    # 功能：关闭后台请求连接池并释放网络资源。
    def close(self):
        self.client.close()
