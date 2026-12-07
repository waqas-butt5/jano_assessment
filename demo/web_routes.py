"""Opt-in local test UI; authentication follows the service configuration."""
import json
from copy import deepcopy
from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse
import httpx

from core.app.contract import APIError, validate_uuid
from core.app.patient_messages import SUMMARY_GENERATING, SUMMARY_REVISING, SUMMARY_CLARIFICATION

WEB_ROOT = Path(__file__).resolve().parent / 'web'
PROJECT_ROOT = Path(__file__).resolve().parents[1]
OPENING_TEXT = 'Please tell me what health problem you have today.'

METRIC_LABELS = {
    'bp_systolic': 'systolic blood pressure', 'bp_diastolic': 'diastolic blood pressure',
    'systolic_bp': 'systolic blood pressure', 'diastolic_bp': 'diastolic blood pressure',
    'heart_rate': 'pulse', 'temperature_c': 'temperature', 'spo2': 'oxygen saturation',
    'pulse_rate': 'pulse', 'oxygen_saturation': 'oxygen saturation',
    'height_cm': 'height', 'weight_kg': 'weight',
    'stethoscope_finding': 'stethoscope finding', 'auscultation': 'stethoscope finding',
    'stethoscope_capture_status': 'stethoscope recording status',
    'otoscope_capture_status': 'otoscope image/video capture status',
    'otoscope_finding': 'recorded otoscopy finding',
    'spirometry': 'spirometry result',
}
METRIC_UNITS = {
    'bp_systolic': 'mmHg', 'bp_diastolic': 'mmHg', 'heart_rate': 'beats/min',
    'systolic_bp': 'mmHg', 'diastolic_bp': 'mmHg', 'pulse_rate': 'beats/min',
    'temperature_c': '°C', 'spo2': '%', 'height_cm': 'cm', 'weight_kg': 'kg',
    'oxygen_saturation': '%',
}


# 功能：把结构化设备读数转换为患者可说出的聊天文本，底层读数仍保持结构化存储。
def measurement_chat(values):
    def display(value):
        return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)

    labels = [METRIC_LABELS.get(metric, metric.replace('_', ' ')) for metric in values]
    request_text = 'Please enter the requested measurement' + ('s' if len(labels) != 1 else '') + ': ' + ', '.join(labels) + '.'
    parts = []
    systolic = values.get('bp_systolic', values.get('systolic_bp'))
    diastolic = values.get('bp_diastolic', values.get('diastolic_bp'))
    if systolic is not None and diastolic is not None:
        parts.append('my blood pressure is ' + display(systolic) + '/' + display(diastolic) + ' mmHg')
    for metric, value in values.items():
        if metric in ('bp_systolic', 'bp_diastolic', 'systolic_bp', 'diastolic_bp') and systolic is not None and diastolic is not None:
            continue
        label = METRIC_LABELS.get(metric, metric.replace('_', ' '))
        unit = METRIC_UNITS.get(metric)
        suffix = (unit if unit == '%' else (' ' + unit if unit else ''))
        parts.append('my ' + label + ' is ' + display(value) + suffix)
    patient_text = (', and '.join(parts) + '.') if parts else 'I could not provide that measurement.'
    return request_text, patient_text[0].upper() + patient_text[1:]


def pre_intake_message(state):
    """Display authorized basic context without impersonating patient speech."""
    context = state.get('context') or {}
    patient = context.get('patient') or {}
    sex = {'F': 'Female', 'M': 'Male', 'other': 'Other',
           'not provided': 'Not provided', 'unknown': 'Not provided'}.get(patient.get('sex'), 'Not provided')
    pregnancy = str(patient.get('pregnancy_status') or 'not provided').replace('_', ' ').capitalize()
    visit = (context.get('todays_visit') or {}).get('visit_type')
    if visit == 'follow_up':
        visit = 'returning'  # Loaded legacy sessions use the same profile label.
    lines = ['Before the conversation',
             'Age: ' + (str(patient['age']) if patient.get('age') is not None else 'Not provided')
             + ' · Sex: ' + sex + ' · Pregnancy status: ' + pregnancy]
    if visit:
        lines.append('Visit type: ' + str(visit).replace('_', ' '))
    readings = (context.get('initial_measurements') or {}).get('measurements') or []
    lines.append('Measurements recorded before the conversation:')
    if not readings:
        lines.append('No readings provided.')
    for reading in readings:
        label = METRIC_LABELS.get(reading['metric'], reading['metric'].replace('_', ' ')).capitalize()
        lines.append(f"{label}: {reading['value']} {reading.get('unit') or ''}".strip())
    return {'role': 'event', 'text': '\n'.join(lines), 'turn_id': 'pre-intake-context'}


# 功能：按显式开关安装本机网页及测试辅助路由，不改变正式接口协议。
def install_test_ui(app, backend, requires_authentication):
    # 功能：提供英文手动测试页面，用于模拟患者操作正式问诊接口。
    @app.get('/testing', include_in_schema=False)
    def page():
        return FileResponse(WEB_ROOT / 'index.html', headers={'Cache-Control': 'no-store'})

    # 功能：仅公开当前请求是否需要认证，帮助本机页面隐藏令牌栏，不返回任何凭据。
    @app.get('/testing/config', include_in_schema=False)
    def configuration(request: Request):
        return {'authentication_required': requires_authentication(request)}

    # 功能：列出本地测试服务允许选择的问诊模型，不向浏览器发送连接凭据。
    @app.get('/testing/api/interview-profiles', include_in_schema=False)
    def interview_profiles():
        engine = app.state.service.engine
        if hasattr(engine, 'available_profiles'):
            return engine.available_profiles()
        return [{'id': 'current', 'model': type(engine).__name__, 'default': True}]

    # 功能：把模型选择固定到尚未开始的新问诊，用于手动问诊。
    def bind_interview_profile(consultation_id, profile):
        profiles = {item['id']: item for item in interview_profiles()}
        if profile not in profiles:
            raise APIError(422, 'INVALID_PROFILE', 'The selected interview profile is unavailable.')
        engine = app.state.service.engine
        if hasattr(engine, 'select_profile'):
            try:
                engine.select_profile(consultation_id, profile)
            except ValueError as exc:
                raise APIError(409, 'PROFILE_CONFLICT', str(exc)) from exc
        return profiles[profile]

    # 功能：让手动测试在创建会话前选择问诊模型，不允许改变已绑定会话的模型。
    @app.post('/testing/api/consultations/{consultation_id}/interview-profile', include_in_schema=False)
    async def select_manual_interview_profile(consultation_id: str, request: Request):
        validate_uuid(consultation_id)
        try:
            body = await request.json()
        except ValueError as exc:
            raise APIError(422, 'INVALID_REQUEST', 'Provide a valid interview profile request.') from exc
        if not isinstance(body, dict) or set(body) != {'interview_profile'}:
            raise APIError(422, 'INVALID_REQUEST', 'interview_profile is required.')
        selected = bind_interview_profile(consultation_id, body.get('interview_profile'))
        return {'consultation_id': consultation_id, 'interview_profile': selected['id'], 'model': selected['model']}

    # 功能：提供测试页面脚本，不在静态资源中嵌入后台或模型凭据。
    @app.get('/testing/app.js', include_in_schema=False)
    def javascript():
        return FileResponse(WEB_ROOT / 'app.js', media_type='text/javascript', headers={'Cache-Control': 'no-store'})

    # 功能：提供本机测试网页的样式文件。
    @app.get('/testing/styles.css', include_in_schema=False)
    def stylesheet():
        return FileResponse(WEB_ROOT / 'styles.css', media_type='text/css')

    # 功能：校验本机患者测试资料，仅允许指定字段交给假后台登记。
    @app.post('/testing/api/consultations', include_in_schema=False)
    async def register(request: Request):
        try:
            body = await request.json()
        except ValueError as exc:
            raise APIError(422, 'INVALID_REQUEST', 'Provide a valid test profile as JSON.') from exc
        allowed = {'consultation_id', 'age', 'sex', 'pregnancy_status', 'visit_type', 'initial_measurements'}
        if not isinstance(body, dict) or set(body) - allowed:
            raise APIError(422, 'INVALID_REQUEST', 'Only approved synthetic context fields are accepted.')
        validate_uuid(body.get('consultation_id'))
        import asyncio
        return await asyncio.to_thread(backend_test_request, backend, 'POST', '/demo/consultations', body)

    # 功能：读取当前问诊的测试通知，便于网页展示异步总结和警报。
    @app.get('/testing/api/notifications', include_in_schema=False)
    def notices(consultation_id: str):
        validate_uuid(consultation_id)
        return backend_test_request(backend, 'GET', '/demo/notifications?consultation_id=' + consultation_id)

    # 功能：仅在测试页面返回已保存的可见问答，供 HTTP 自动患者会话实时观察。
    @app.get('/testing/api/consultations/{consultation_id}/transcript', include_in_schema=False)
    def transcript(consultation_id: str):
        validate_uuid(consultation_id)
        service = app.state.service
        with service.store.read() as db:
            state = service.store.load(db, consultation_id)
        if state is None:
            raise APIError(404, 'NOT_FOUND', 'The consultation does not exist.')
        messages = [pre_intake_message(state)]
        if state.get('pre_intake'):
            messages.append({'role': 'event', 'text': 'Please wait while I check your initial measurements.',
                             'turn_id': 'pre-intake-checking'})
        initial_ids = {r['measurement_id'] for r in
                       (state.get('context', {}).get('initial_measurements') or {}).get('measurements', [])}
        audit = state.get('audit', [])
        audit_index = 0
        internal = state.get('interview_data', {}).get('transcript', [])
        issued_questions = {a.get('question') for a in audit if a.get('question')}
        issued_questions.add(state.get('questions', {}).get(state.get('current_question_id')))
        for index, item in enumerate(internal):
            speaker = item.get('speaker')
            if speaker == 'assistant' and item.get('text'):
                if item.get('turn_id') == 'A0' and item['text'] not in issued_questions:
                    continue  # Historical provisional opening was never sent.
                # Measurement transitions can reuse the same internal A-number
                # because no patient turn occurred. Include transcript position
                # so the browser does not discard distinct assistant messages.
                base_turn_id = item.get('turn_id') or 'assistant'
                messages.append({
                    'role': 'ai',
                    'text': item['text'],
                    'turn_id': base_turn_id + '-' + str(index),
                })
            elif speaker == 'patient' and item.get('text'):
                # The model transcript stores patient turns but API audit owns
                # the actual question IDs. Merge them to retain full Q/A order.
                audited = audit[audit_index] if audit_index < len(audit) else None
                if audited is not None:
                    if audited.get('question'):
                        messages.append({
                            'role': 'ai', 'text': audited['question'],
                            'turn_id': audited.get('question_id') or ('question-' + str(audit_index)),
                        })
                    messages.append({
                        'role': 'patient', 'text': audited.get('answer') or item['text'],
                        'turn_id': audited.get('message_id') or item.get('turn_id') or ('patient-' + str(index)),
                    })
                    audit_index += 1
                else:
                    messages.append({
                        'role': 'patient', 'text': item['text'],
                        'turn_id': item.get('turn_id') or ('patient-' + str(index)),
                    })
            elif speaker == 'device':
                evidence = state.get('interview_data', {}).get('evidence', {}).get(item.get('turn_id'), [])
                if any(ref.get('source_id') in initial_ids for ref in evidence):
                    continue
                values = item.get('measurements') or {}
                turn_id = item.get('turn_id') or ('device-' + str(index))
                # Device results are recorded data, never fabricated Q/A.
                lines = [f"{METRIC_LABELS.get(metric, metric)}: {value} {METRIC_UNITS.get(metric, '')}".strip()
                         for metric, value in values.items()]
                messages.append({'role': 'event', 'text': 'Measurements recorded\n' + '\n'.join(lines),
                                 'turn_id': turn_id + '-readings'})
        # Demo engines have no internal transcript, and a model transcript can
        # lag the API audit during a request. Append any remaining audited Q/A.
        for index, item in enumerate(audit[audit_index:], start=audit_index):
            if item.get('question'):
                messages.append({'role': 'ai', 'text': item['question'], 'turn_id': item.get('question_id') or ('question-' + str(index))})
            if item.get('answer'):
                messages.append({'role': 'patient', 'text': item['answer'], 'turn_id': item.get('message_id') or ('answer-' + str(index))})
        current_id = state.get('current_question_id')
        current = state.get('questions', {}).get(current_id)
        if current and not any(item.get('turn_id') == current_id for item in messages):
            messages.append({'role': 'ai', 'text': current, 'turn_id': current_id})
        for summary in state.get('summary_history', []):
            text = summary.get('patient_confirmation_text')
            if text:
                messages.append({
                    'role': 'event',
                    'text': SUMMARY_GENERATING,
                    'turn_id': 'summary-generating-' + str(summary.get('summary_version')),
                })
                messages.append({
                    'role': 'ai', 'text': text,
                    'turn_id': 'summary-' + str(summary.get('summary_version')),
                })
                version = summary.get('summary_version')
                for reply in state.get('summary_replies', []):
                    if reply['summary_version'] == version and reply['decision'] == 'clarify':
                        messages.extend([
                            {'role': 'patient', 'text': reply['text'], 'turn_id': 'review-reply-' + reply['message_id']},
                            {'role': 'ai', 'text': SUMMARY_CLARIFICATION, 'turn_id': 'review-clarify-' + reply['message_id']},
                        ])
                for correction in state.get('corrections', []):
                    if correction['summary_version'] == version:
                        messages.extend([
                            {'role': 'patient', 'text': correction.get('patient_text') or correction['corrections_context'],
                             'turn_id': 'review-correction-' + correction['confirmation_id']},
                            {'role': 'ai', 'text': SUMMARY_REVISING, 'turn_id': 'review-revising-' + correction['confirmation_id']},
                        ])
        if state.get('status') in ('summary_generating', 'summary_revising'):
            next_version = (state.get('latest_summary_version') or 0) + 1
            messages.append({
                'role': 'event',
                'text': SUMMARY_GENERATING,
                'turn_id': 'summary-generating-' + str(next_version),
            })
        confirmation = state.get('confirmation')
        if confirmation and confirmation.get('decision') == 'confirm':
            confirmation_id = str(confirmation.get('confirmation_id'))
            messages.append({
                'role': 'patient' if confirmation.get('patient_text') else 'event',
                'text': confirmation.get('patient_text') or 'Patient confirmed the summary.',
                'turn_id': 'confirmation-' + confirmation_id,
            })
            closing_text = (state.get('confirmation_response') or {}).get('message')
            if closing_text:
                messages.append({
                    'role': 'ai', 'text': closing_text,
                    'turn_id': 'handoff-' + confirmation_id,
                })
        # The internal transcript may contain both the fixed A0 opening and the
        # service's current question with identical text. Show it only once.
        deduplicated = []
        opening_seen = False
        for message in messages:
            normalized = ' '.join(message['text'].replace('’', "'").split())
            if message['role'] == 'ai' and normalized.endswith(' '.join(OPENING_TEXT.replace('’', "'").split())):
                if opening_seen:
                    continue
                opening_seen = True
            if (deduplicated and message['role'] == deduplicated[-1]['role']
                    and ' '.join(message['text'].split()) == ' '.join(deduplicated[-1]['text'].split())):
                continue
            deduplicated.append(message)
        physician_text = None
        if state['status'] in ('completed', 'escalated'):
            target = confirmation if state['status'] == 'completed' else (
                state['summary_history'][-1] if state.get('summary_history') else {})
            packages = state.get('physician_summary_history', []) + [state.get('physician_summary_package') or {}]
            package = next((item for item in packages
                            if item.get('summary_id') == (target or {}).get('summary_id')
                            and item.get('summary_version') == (target or {}).get('summary_version')), {})
            physician_text = package.get('physician_summary_text') or (package.get('content') or {}).get('physician_summary')
        return {
            'consultation_id': consultation_id,
            'status': state['status'],
            'messages': deduplicated,
            'physician_summary_text': physician_text,
            'current_question_id': state.get('current_question_id'),
        }

# 功能：只代理固定的本机测试后台操作，校验错误并保持后台令牌不进入浏览器。
def backend_test_request(backend, method, path, body=None):
    try:
        response = backend.client.request(method, path, json=body)
        data = response.json()
        if response.is_error:
            raise APIError(response.status_code if response.status_code in (401, 403, 409, 422) else 503,
                           'TEST_BACKEND_ERROR', 'The mock backend rejected the request or does not support this test endpoint.')
        return data
    except (httpx.HTTPError, ValueError) as exc:
        raise APIError(503, 'TEST_BACKEND_UNAVAILABLE', 'The mock backend could not be reached.') from exc
