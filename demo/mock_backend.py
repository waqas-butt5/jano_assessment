"""Mock backend with test context registration and notification inspection."""
from copy import deepcopy
from threading import Lock
from typing import Literal, Optional

from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel, Field, ConfigDict, model_validator
from core.app.engine import new_id
from core.app.config import ServiceSettings
from core.app.contract import APIError, validate_uuid, validate
from core.app.service import now

app = FastAPI(title='Demo Backend')
PATIENT_ID = new_id()
notifications = {}
contexts = {}
registration_profiles = {}
data_lock = Lock()


class DemoContextRequest(BaseModel):
    consultation_id: str
    age: Optional[int] = Field(default=None, ge=0)
    sex: Literal['F', 'M', 'other', 'not_provided', 'unknown', 'not provided'] = 'not provided'
    age_days: Optional[int] = Field(default=None, ge=0)
    pregnancy_status: Optional[Literal['not_pregnant', 'pregnant', 'not_applicable', 'prefer_not_to_say']] = None
    preferred_language: str = 'en'
    initial_measurements: Optional[dict] = None
    summary: Optional[str] = None
    summary_generated_at: Optional[str] = None
    reason: Optional[str] = None
    ordered_lab_test_ids: list[str] = Field(default_factory=list)
    availability: dict[str, Literal['available', 'not_recorded', 'not_authorized', 'unavailable']] = Field(default_factory=dict)
    visit_type: Literal['first', 'returning', 'follow_up', 'urgent', 'telehealth'] = 'first'
    background: dict[Literal['allergies', 'conditions', 'medications', 'family_history',
                            'social_history', 'recent_consultations', 'lab_results',
                            'changes_since_last_visit', 'follow_ups', 'documents'], list[dict]] = Field(default_factory=dict)
    model_config = ConfigDict(extra='forbid')

    @model_validator(mode='after')
    def apply_pregnancy_status_default(self):
        if self.visit_type == 'follow_up':
            self.visit_type = 'returning'  # Compatibility for older manual clients.
        if self.pregnancy_status is None:
            self.pregnancy_status = 'not_applicable' if self.sex == 'M' else 'prefer_not_to_say'
        return self


# 功能：返回已登记的测试背景，未登记时组装默认的合成患者背景。
def context(consultation_id):
    with data_lock:
        if consultation_id in contexts:
            return deepcopy(contexts[consultation_id])
    lists = ['allergies', 'conditions', 'medications', 'family_history', 'social_history',
             'recent_consultations', 'lab_results', 'changes_since_last_visit', 'follow_ups', 'documents']
    return dict(schema_version='2.2-draft.1', generated_at=now(), as_of=None,
                patient=dict(patient_id=PATIENT_ID, age=42, sex='F', pregnancy_status='prefer_not_to_say', preferred_language='en',
                             summary=None, summary_generated_at=None),
                todays_visit=dict(consultation_id=consultation_id, reason=None, visit_type='telehealth', ordered_lab_test_ids=[]),
                availability={key: 'not_recorded' for key in lists}, consent_recording=True,
                **{key: [] for key in lists})


# 功能：验证假后台服务令牌，避免测试记录被未认证请求读取或修改。
@app.middleware('http')
async def authenticate(request: Request, call_next):
    from fastapi.responses import JSONResponse
    token = ServiceSettings().token('backend_service_token')
    if not token or request.headers.get('Authorization') != 'Bearer ' + token:
        return JSONResponse(status_code=401, content={'detail': 'Invalid demo backend token'})
    return await call_next(request)


# 功能：为模拟问诊登记初始资料，相同资料重试时保持患者关联不变。
@app.post('/demo/consultations', status_code=201)
def register_context(body: DemoContextRequest):
    try:
        validate_uuid(body.consultation_id)
    except APIError as exc:
        raise HTTPException(422, 'consultation_id must be a lowercase UUID v4.') from exc
    value = context(body.consultation_id)
    value['patient'].update(patient_id=new_id(), age=body.age, sex=body.sex,
                            age_days=body.age_days, pregnancy_status=body.pregnancy_status,
                            preferred_language=body.preferred_language, summary=body.summary,
                            summary_generated_at=body.summary_generated_at)
    value['todays_visit'].update(visit_type=body.visit_type, reason=body.reason,
                                  ordered_lab_test_ids=body.ordered_lab_test_ids)
    for category, records in body.background.items():
        value[category] = deepcopy(records)
        value['availability'][category] = 'available' if records else 'not_recorded'
    value['availability'].update(body.availability)
    if body.initial_measurements is not None:
        value['schema_version'] = '2.3-draft.1'
        value['initial_measurements'] = deepcopy(body.initial_measurements)
    try:
        validate('Context', value)
    except APIError as exc:
        raise HTTPException(422, 'The registered background does not match the Context contract.') from exc
    profile = body.model_dump(exclude={'consultation_id'})
    with data_lock:
        existing = contexts.get(body.consultation_id)
        if existing is not None:
            if registration_profiles.get(body.consultation_id) != profile:
                raise HTTPException(409, 'A different test profile is already registered for this consultation.')
            return dict(consultation_id=body.consultation_id, patient_id=existing['patient']['patient_id'])
        contexts[body.consultation_id] = value
        registration_profiles[body.consultation_id] = profile
    return dict(consultation_id=body.consultation_id, patient_id=value['patient']['patient_id'])


# 功能：返回假后台组装的本次患者背景。
@app.get('/ai/consultations/{consultation_id}/context')
def get_context(consultation_id: str):
    return context(consultation_id)


# 功能：接收并记录指定问诊的业务通知，按通知类型返回正确的接收回执。
@app.post('/ai/consultations/{consultation_id}/{endpoint}', status_code=202)
async def receive(consultation_id: str, endpoint: str, request: Request):
    if endpoint not in ('status', 'alerts', 'summary-previews', 'physician_summary', 'close'):
        raise HTTPException(404)
    payload = await request.json()
    event_id = payload.get('event_id', payload.get('alert_id'))
    with data_lock:
        notifications[event_id] = dict(consultation_id=consultation_id, endpoint=endpoint, payload=payload)
    receipt = {'event_id': event_id, 'received': True}
    if endpoint != 'close':
        receipt['received_at'] = now()
    return receipt


# 功能：按问诊编号筛选已接收通知，供测试客户端核对异步结果。
@app.get('/demo/notifications')
def show_notifications(consultation_id: Optional[str] = None):
    with data_lock:
        return deepcopy([notice for notice in notifications.values()
                         if consultation_id is None or notice['consultation_id'] == consultation_id])
