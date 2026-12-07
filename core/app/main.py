"""HTTP authentication, validation, idempotency, and explicit service calls."""
import asyncio
from copy import deepcopy
import hashlib
import hmac
import json
import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .backend import BackendClient
from .config import ServiceSettings
from .contract import APIError, SPEC, validate, validate_uuid
from .service import ConsultationService
from .storage import Store
from .telemetry import telemetry_payload
from .worker import deliver_notifications
# Temporarily disabled for delivery: keep hidden-diagnosis code/history, make no calls.
# from .internal_differentials import enqueue_snapshot, generate_pending_snapshots
from .observability import TRACE, UUID_PATTERN, configure_logging, log_event, request_identity, set_stage


# 功能：周期执行后台操作，记录失败并在下一轮继续处理，退出信号到达时停止。
async def worker_loop(operation, stop, *args):
    while not stop.is_set():
        try:
            await asyncio.to_thread(operation, *args)
        except Exception as exc:
            log_event('background_task_failed', level=logging.ERROR,
                      operation=operation.__name__, error_type=type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=1)
        except asyncio.TimeoutError:
            pass


# 功能：组装正式接口、认证、问诊引擎和后台任务，允许测试时显式注入替代引擎。
def create_app(store=None, backend=None, engine=None, token=None, background=True):
    config = ServiceSettings()
    log_path = config.log_path()
    configure_logging(log_path, config.log_max_bytes, config.log_backup_count)
    token = token or config.token('ai_service_token')
    if not token and not config.local_test_no_auth:
        raise RuntimeError('Set AI_SERVICE_TOKEN before starting the service.')
    if engine is None:
        from .interview_engine import InterviewEngine
        engine = InterviewEngine()
    if backend is None:
        backend_url = config.backend_base_url
        backend_token = config.token('backend_service_token')
        if not backend_url or not backend_token:
            raise RuntimeError('Set BACKEND_BASE_URL and BACKEND_SERVICE_TOKEN before starting the service.')
        backend = BackendClient(backend_url, backend_token)
    if store is None:
        store = Store(config.database_file())
    service = ConsultationService(store, backend, engine)

    # 功能：随应用启动后台任务，并在退出时等待任务结束和关闭后台客户端。
    @asynccontextmanager
    async def lifespan(app):
        stop = asyncio.Event()
        tasks = []
        if background:
            tasks = [asyncio.create_task(worker_loop(service.generate_summaries, stop)),
                     asyncio.create_task(worker_loop(deliver_notifications, stop, service))]
            # if service.internal_differential_mode == 'every_5_turns':
            #     tasks.append(asyncio.create_task(worker_loop(generate_pending_snapshots, stop, service)))
        yield
        stop.set()
        for task in tasks:
            await task
        backend.close()

    app = FastAPI(title='AI Consultation API', lifespan=lifespan)
    app.state.service = service
    app.state.log_file = log_path
    log_event('service_initialized', engine=type(engine).__name__)

    # 功能：仅在显式开启测试免验证且连接来源属于配置的本机地址时跳过令牌检查。
    def requires_authentication(request):
        local_peer = request.client is not None and request.client.host in config.local_test_no_auth_hosts
        return not (config.local_test_no_auth and local_peer)

    app.state.requires_authentication = requires_authentication

    # 功能：验证服务令牌、请求编号和幂等键，并为响应补充追踪信息。
    @app.middleware('http')
    async def security(request, call_next):
        started = time.perf_counter()
        request.state.started_at = started
        incoming_id = request.headers.get('X-Request-ID', '')
        request.state.request_id = incoming_id if UUID_PATTERN.fullmatch(incoming_id) else str(uuid4())
        cid, route = request_identity(request.url.path)
        query_id = request.query_params.get('consultation_id', '')
        if cid is None and UUID_PATTERN.fullmatch(query_id):
            cid = query_id
        request.state.consultation_id = cid
        request.state.error_code = None
        trace_token = TRACE.set({'request_id': request.state.request_id, 'consultation_id': cid})
        log_event('http_request_started', method=request.method, route=route)
        response = None
        try:
            if request.url.path.startswith(('/v1/', '/testing/api/')):
                expected = 'Bearer ' + (token or '')
                if requires_authentication(request) and (not token or not hmac.compare_digest(request.headers.get('Authorization', ''), expected)):
                    raise APIError(401, 'UNAUTHENTICATED', 'The service token is invalid.')
                if request.method == 'POST':
                    request.state.include_telemetry = route == '/v1/consultations' or route in (
                        '/v1/consultations/{consultation_id}/messages',
                        '/v1/consultations/{consultation_id}/measurements',
                        '/v1/consultations/{consultation_id}/summary-confirmations',
                        '/v1/consultations/{consultation_id}/close',
                    )
                    request_id = request.headers.get('X-Request-ID', '')
                    validate_uuid(request_id)
                    request.state.request_id = request_id
                    key = request.headers.get('Idempotency-Key', '')
                    if not key.strip() or len(key) > 200:
                        raise APIError(422, 'INVALID_REQUEST', 'Provide an Idempotency-Key containing between 1 and 200 characters.')
            response = await call_next(request)
        except APIError as exc:
            response = error_response(request, exc)
        except Exception as exc:
            log_event('http_request_exception', level=logging.ERROR, error_type=type(exc).__name__)
            response = error_response(request, APIError(503, 'SERVICE_UNAVAILABLE', 'The service is temporarily unavailable.'))
        finally:
            log_event('http_request_finished', method=request.method, route=route,
                      request_id=request.state.request_id, consultation_id=request.state.consultation_id,
                      http_status=response.status_code if response is not None else 499,
                      error_code=request.state.error_code,
                      duration_ms=round((time.perf_counter() - started) * 1000, 2),
                      consultation_status=getattr(request.state, 'consultation_status', None),
                      idempotency_replay=getattr(request.state, 'idempotency_replay', False))
            TRACE.reset(trace_token)
        response.headers['X-Request-ID'] = request.state.request_id
        return response

    # 功能：把业务异常转换成协议规定的英文错误响应。
    @app.exception_handler(APIError)
    async def api_error(request, exc):
        return error_response(request, exc)

    # 功能：把未知路径和不支持的方法转换成统一英文错误响应。
    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error_response(request, APIError(exc.status_code, 'HTTP_ERROR', 'The requested path or HTTP method is unavailable.'))

    # 功能：返回服务运行状态及当前引擎类型，供启动探测与本机联调使用。
    @app.get('/health')
    def health():
        return {'status': 'ok', 'engine': type(engine).__name__}

    # 功能：创建本次问诊，准备背景和首问，后续轮次继续使用同一问诊编号。
    @app.post('/v1/consultations', status_code=201)
    async def start(request: Request):
        body = await read_body(request, 'StartRequest')
        return await asyncio.to_thread(execute, request, service, 'start', body['consultation_id'], body, 201, 'StartResponse')

    # 功能：校验患者回答及当前问题关联，追加输入后调用问诊引擎。
    @app.post('/v1/consultations/{consultation_id}/messages')
    async def message(consultation_id: str, request: Request):
        body = await read_body(request, 'PatientMessage')
        return await asyncio.to_thread(execute, request, service, 'message', consultation_id, body, 200, 'PatientMessageResponse')

    # 功能：提交原始测量结果，检查任务和复测关联，再返回下一业务动作。
    @app.post('/v1/consultations/{consultation_id}/measurements')
    async def measurements(consultation_id: str, request: Request):
        body = await read_body(request, 'MeasurementSubmission')
        return await asyncio.to_thread(execute, request, service, 'measurements', consultation_id, body, 200, 'MeasurementResponse')

    # 功能：读取当前问诊快照，用于断线恢复和异步总结轮询。
    @app.get('/v1/consultations/{consultation_id}/status')
    def status(consultation_id: str, request: Request):
        validate_uuid(consultation_id)
        with store.read() as db:
            state = service.require_state(db, consultation_id)
            request.state.consultation_status = state['status']
            return service.snapshot(state)

    # 功能：供后端获取病人已确认的S/O及医生阅读文本；只读查询不增加通知序号。
    @app.get('/v1/consultations/{consultation_id}/physician_summary')
    def confirmed_summary(consultation_id: str, request: Request):
        validate_uuid(consultation_id)
        with store.read() as db:
            state = service.require_state(db, consultation_id)
            request.state.consultation_status = state['status']
            return service.confirmed_summary(state)

    # 功能：查询指定问诊的持久化业务阶段、进程内活动、最近结果和待投递通知数量。
    @app.get('/v1/consultations/{consultation_id}/runtime')
    def runtime(consultation_id: str, request: Request):
        validate_uuid(consultation_id)
        activity = service.activities.snapshot(consultation_id)
        with store.read() as db:
            state = store.load(db, consultation_id)
            if state is None and not activity['busy']:
                raise APIError(404, 'NOT_FOUND', 'The consultation does not exist.')
            pending = db.execute('SELECT COUNT(*) FROM outbox WHERE consultation_id=? AND delivered=0',
                                 (consultation_id,)).fetchone()[0]
        current_status = state['status'] if state else 'initializing'
        request.state.consultation_status = current_status
        return dict(consultation_id=consultation_id, consultation_status=current_status,
                    pending_notifications=pending, ai_service=activity)

    # 功能：接收总结确认请求，校验字段后交给统一业务执行入口。
    @app.post('/v1/consultations/{consultation_id}/summary-confirmations', status_code=202)
    async def confirmation(consultation_id: str, request: Request):
        body = await read_body(request, 'SummaryReplyRequest')
        return await asyncio.to_thread(execute, request, service, 'summary_reply', consultation_id, body, 202, 'SummaryReplyResponse')

    # 功能：关闭当前资源或停止当前问诊，具体行为由所属类决定。
    @app.post('/v1/consultations/{consultation_id}/close')
    async def close(consultation_id: str, request: Request):
        body = await read_body(request, 'CloseRequest')
        return await asyncio.to_thread(execute, request, service, 'close', consultation_id, body, 200, 'CloseResponse')

    # 功能：提供当前服务的英文接口说明，排除后台侧接口并应用运行时协议修正。
    def openapi():
        # Expose the API contract in Swagger; backend /ai endpoints are not hosted by this service.
        spec = deepcopy(SPEC)
        spec['components']['schemas']['Error']['properties']['error']['properties']['details'] = {'type': 'object'}
        spec['paths']['/v1/consultations/{consultation_id}/runtime'] = {'get': {
            'summary': 'Inspect consultation AI runtime activity',
            'description': 'Process-local live operations and the persisted consultation status. No patient content is returned.',
            'parameters': [{'name': 'consultation_id', 'in': 'path', 'required': True,
                            'schema': {'type': 'string', 'format': 'uuid'}}],
            'responses': {'200': {'description': 'Current activity and notification backlog',
                                  'content': {'application/json': {'schema': {'type': 'object'}}}}}}}
        return dict(spec, paths={key: value for key, value in SPEC['paths'].items() if key.startswith('/v1/')},
                    servers=[{'url': '/'}])

    app.openapi = openapi
    return app


# 功能：构建包含请求追踪编号、错误码及可重试标记的统一响应。
def error_response(request, exc):
    request.state.error_code = exc.code
    body = dict(request_id=request.state.request_id, error=dict(
        code=exc.code, message=exc.message, retryable=exc.status in (429, 503), details=exc.details))
    if getattr(request.state, 'include_telemetry', False):
        body['telemetry'] = response_telemetry(request, request.app.state.service)
    return JSONResponse(status_code=exc.status, content=body)


# 功能：按本次 HTTP 请求返回耗时和运行记录，幂等重放只记录本次实际工作。
def response_telemetry(request, service):
    return telemetry_payload(service.versions, request.state.request_id, request.state.started_at,
                             getattr(request.state, 'operation_metrics', None),
                             getattr(request.state, 'idempotency_replay', False))


# 功能：拒绝非有限数字，避免不合法的数值进入请求指纹和存储。
def reject_nonfinite(value):
    raise ValueError('JSON does not allow nonfinite numbers')


# 功能：解析请求中的文本对象数据并按接口模式校验字段。
async def read_body(request, schema):
    try:
        body = json.loads(await request.body(), parse_constant=reject_nonfinite)
    except (ValueError, UnicodeDecodeError) as exc:
        raise APIError(422, 'INVALID_REQUEST', 'The request body must be valid UTF-8 JSON.') from exc
    validate(schema, body)
    return body


# 功能：按幂等键与会话串行处理请求，在事务外调用模型，再原子保存结果和通知。
def execute(request, service, operation, consultation_id, body, status_code, response_schema):
    validate_uuid(consultation_id)
    request.state.consultation_id = consultation_id
    key = request.headers['Idempotency-Key']
    serialized = json.dumps([request.method, request.url.path, body], sort_keys=True, ensure_ascii=False, allow_nan=False)
    fingerprint = hashlib.sha256(serialized.encode()).hexdigest()
    with service.activities.operation(consultation_id, operation) as metrics:
        request.state.operation_metrics = metrics
        set_stage('waiting_session_lock')
        # Serialize only this request key and consultation, never unrelated consultations.
        with service.request_locks.hold(key), service.session_locks.hold(consultation_id):
            set_stage('processing_request')
            with service.store.read() as db:
                previous = db.execute('SELECT * FROM requests WHERE key=?', (key,)).fetchone()
                original = service.store.load(db, consultation_id)
            request.state.consultation_status = original['status'] if original else None
            if previous:
                if previous['fingerprint'] != fingerprint:
                    raise APIError(409, 'IDEMPOTENCY_CONFLICT', 'An idempotency key cannot be reused for a different request.')
                request.state.idempotency_replay = True
                log_event('idempotency_replayed', consultation_status=request.state.consultation_status)
                result = json.loads(previous['response'])
                result['telemetry'] = response_telemetry(request, service)
                return JSONResponse(status_code=previous['status'], content=result)
            notifications = []
            if operation == 'start':
                if original is not None:
                    raise APIError(409, 'STATE_CONFLICT', 'The consultation already exists. Retry with the original Idempotency-Key.')
                state, result = service.start(body, notifications)
            else:
                if original is None:
                    raise APIError(404, 'NOT_FOUND', 'The consultation does not exist.')
                state = deepcopy(original)
                handlers = {'message': service.message, 'measurements': service.measurements,
                            'summary_reply': service.summary_reply, 'close': service.close}
                result = handlers[operation](state, body, notifications)
            validate(response_schema, result, dependency=True)
            if result.get('action') in ('generate_summary', 'enter_alert') and service.summary_pending(state):
                state['summary_trigger_request_id'] = request.state.request_id
            # Context fetches and model calls have finished before this short transaction.
            with service.store.transaction() as db:
                if service.store.load(db, consultation_id) != original:
                    raise APIError(409, 'STATE_CONFLICT', 'The consultation changed while the request was processing. Retry after checking its state.')
                service.store.save(db, state)
                # if service.internal_differential_mode == 'every_5_turns':
                #     enqueue_snapshot(db, state, service.engine)
                service.store.save_notifications(db, notifications)
                db.execute('INSERT INTO requests VALUES (?, ?, ?, ?)',
                           (key, fingerprint, status_code, json.dumps(result, ensure_ascii=False)))
            request.state.consultation_status = state['status']
            log_event('consultation_state_committed', status_before=original['status'] if original else None,
                      status_after=state['status'], action=result.get('action'),
                      pending_notifications_created=len(notifications))
            result['telemetry'] = response_telemetry(request, service)
            return JSONResponse(status_code=status_code, content=result)
