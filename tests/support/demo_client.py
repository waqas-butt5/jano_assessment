"""Run the local workflow: start, answer, measure, summarize, revise, and confirm."""
import time
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

from core.app.config import ServiceSettings


# 功能：生成小写第四版通用唯一标识，作为接口事件或业务对象编号。
def new_id():
    return str(uuid4())


# 功能：返回带时区的当前时间，供事件和测量记录追踪。
def now():
    return datetime.now(timezone.utc).isoformat()


# 功能：为演示请求生成追踪和幂等标识，提交后检查响应是否成功。
def post(client, path, body):
    response = client.post(path, json=body, headers={'X-Request-ID': new_id(), 'Idempotency-Key': new_id()})
    response.raise_for_status()
    return response.json()


# 功能：构造演示患者回答载荷，生成消息编号并关联当前问题。
def answer(question_id, text):
    return dict(message_id=new_id(), reply_to_question_id=question_id, text=text, occurred_at=now())


# 功能：等待假后台收到指定版本的总结，超时则报告测试未完成。
def wait_summary(backend, consultation_id, version):
    for attempt in range(100):
        response = backend.get('/demo/notifications')
        response.raise_for_status()
        for notice in response.json():
            payload = notice['payload']
            if (notice['consultation_id'] == consultation_id and notice['endpoint'] == 'summary-previews'
                    and payload['summary_version'] == version):
                return payload
        time.sleep(0.1)
    raise RuntimeError('No summary notification received within 10 seconds. Check both services and their configuration.')


# 功能：执行创建、回答、测量、总结修改和确认的完整本机示例。
def main():
    config = ServiceSettings()
    ai_token = config.token('ai_service_token', 'local-ai-demo-token')
    backend_token = config.token('backend_service_token', 'local-backend-demo-token')
    with httpx.Client(base_url=config.ai_base_url, headers={'Authorization': 'Bearer ' + ai_token}) as ai, \
            httpx.Client(base_url=config.backend_base_url,
                         headers={'Authorization': 'Bearer ' + backend_token}) as backend:
        consultation_id = new_id()
        path = '/v1/consultations/' + consultation_id
        first = post(ai, '/v1/consultations', {'consultation_id': consultation_id})
        followup = post(ai, path + '/messages', answer(first['question_id'], 'Demo patient report: cough for three days.'))
        task = post(ai, path + '/messages', answer(followup['question_id'], '/measure'))
        readings = []
        for metric, value in [('bp_systolic', 120), ('bp_diastolic', 80)]:
            readings.append(dict(measurement_id=new_id(), metric=metric, value=value, unit='mmHg',
                                 measured_at=now(), device_id='demo-device', repeat_of_measurement_id=None, source='device'))
        followup = post(ai, path + '/measurements', dict(mearsument_request_id=task['mearsument_request_id'],
                         outcome='completed', failure_reason=None, measurements=readings))
        post(ai, path + '/messages', answer(followup['question_id'], '/summary'))
        preview = wait_summary(backend, consultation_id, 1)
        post(ai, path + '/summary-confirmations', dict(message_id=new_id(), summary_id=preview['summary_id'],
             summary_version=1, text='Demo correction: symptoms have lasted five days.', occurred_at=now()))
        revised = wait_summary(backend, consultation_id, 2)
        result = post(ai, path + '/summary-confirmations', dict(message_id=new_id(), summary_id=revised['summary_id'],
                      summary_version=2, text="Yes, that's correct.", occurred_at=now()))
        print('End-to-end workflow completed:', result['status'])
        print('Consultation ID:', consultation_id)
        print('Summary version:', result['summary_version'])


if __name__ == '__main__':
    main()
