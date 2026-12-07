"""Explicit workflows: the service maintains state and associations; the engine selects actions."""
from datetime import datetime, timezone
from copy import deepcopy
import logging
from concurrent.futures import ThreadPoolExecutor
from .concurrency import KeyedLocks
from .config import ServiceSettings
from .contract import APIError, SPEC, validate, prerequisite_issues, missing_prerequisites
from .engine import new_id
from .observability import ActivityTracker, log_event, set_stage
from . import pre_intake
from .patient_messages import (SUMMARY_GENERATING, SUMMARY_REVISING,
                               CLINICIAN_HANDOFF, SUMMARY_CLARIFICATION, summary_review_text)
from .physician_summary import build_physician_summary_text, record_summary_revision
from .telemetry import DOCS_VERSION, telemetry_payload


def explicitly_declines_pending_measurement(text):
    """Recognize a clear refusal without treating a relevance question as one."""
    normalized = ' '.join(text.lower().replace("’", "'").split())
    apostrophe_free = normalized.replace("'", "")
    refusal_phrases = (
        "i dont want", "i do not want", "i wont", "i will not",
        "i refuse", "i decline", "id rather not", "i would rather not",
        "can we skip", "please skip", "not comfortable",
    )
    return any(phrase in apostrophe_free for phrase in refusal_phrases)


# 功能：返回带时区的当前时间，供事件和测量记录追踪。
def now():
    return datetime.now(timezone.utc).isoformat()


# 功能：抛出状态冲突错误，让调用方检查最新问诊状态后重试。
def conflict(message):
    raise APIError(409, 'STATE_CONFLICT', message)


class ConsultationService:
    # 功能：组合状态存储、模型引擎及会话锁，管理接口业务生命周期。
    def __init__(self, store, backend, engine):
        self.activities = ActivityTracker()
        self.store = store
        self.backend = backend
        self.engine = engine
        self.session_locks = KeyedLocks()
        self.request_locks = KeyedLocks()
        self.summary_locks = KeyedLocks()
        settings = ServiceSettings()
        self.versions = dict(software_version=settings.ai_software_version, api_version=SPEC['info']['version'],
                             docs_version=DOCS_VERSION)
        self.summary_workers = settings.max_concurrent_summaries
        self.internal_differential_mode = settings.internal_differential_mode
        if self.summary_workers < 1:
            raise ValueError('MAX_CONCURRENT_SUMMARIES must be positive.')

    # 功能：读取必须存在的问诊状态，不存在时返回资源错误。
    def require_state(self, db, consultation_id):
        state = self.store.load(db, consultation_id)
        if state is None:
            raise APIError(404, 'NOT_FOUND', 'The consultation does not exist.')
        return state

    # 功能：提取协议允许对外查询的状态字段，不暴露内部对话缓存。
    def snapshot(self, state):
        keys = ('consultation_id', 'status', 'last_event_sequence', 'last_activity_at',
                'pending_measurement', 'latest_summary_version', 'safety')
        result = {key: state[key] for key in keys}
        validate('ConsultationState', result, dependency=True)
        return result

    # 功能：按确认记录精确读取已确认摘要版本，未确认时拒绝返回医生交付摘要。
    def confirmed_summary(self, state):
        confirmation = state.get('confirmation') or {}
        handoff = state['status'] == 'escalated'
        if handoff:
            if state.get('escalation_summary_status') != 'completed':
                raise APIError(409, 'SUMMARY_NOT_READY', 'The escalation handoff summary is still being prepared.')
            summary_id = state['summary_id']
            version = state['latest_summary_version']
        else:
            if state['status'] != 'completed' or confirmation.get('decision') != 'confirm':
                raise APIError(409, 'SUMMARY_NOT_CONFIRMED', 'The patient has not confirmed a summary for this consultation.')
            summary_id = confirmation['summary_id']
            version = confirmation['summary_version']
        preview = next((item for item in reversed(state['summary_history'])
                        if item['summary_id'] == summary_id and item['summary_version'] == version), None)
        if preview is None:
            raise APIError(503, 'SUMMARY_UNAVAILABLE', 'The saved summary version is unavailable.')
        packages = state.get('physician_summary_history', []) + [state.get('physician_summary_package') or {}]
        package = next((item for item in packages
                        if item.get('summary_id') == summary_id
                        and item.get('summary_version') == version), None)
        text = (package or {}).get('physician_summary_text')
        if not text:
            # 兼容已经保存的旧版本文本，只读取，不在查询或确认接口重新生成。
            text = ((package or {}).get('content') or {}).get('physician_summary')
        if not text:
            raise APIError(503, 'SUMMARY_UNAVAILABLE', 'The prepared physician summary text is unavailable.')
        content = deepcopy(preview['content'])
        result = dict(consultation_id=state['consultation_id'], patient_id=preview['patient_id'],
                      summary_id=preview['summary_id'], summary_version=preview['summary_version'],
                      completion_reason=preview['completion_reason'], generated_at=preview['generated_at'],
                      confirmed_at=None if handoff else confirmation['confirmed_at'],
                      confirmation_status='not_required' if handoff else 'confirmed',
                      content=content, physician_summary_text=text)
        validate('ConfirmedSummary', result, dependency=True)
        return result

    # 功能：由已保存的摘要构建医生交付通知，确认与升级共用同一请求格式。
    def physician_summary_notice(self, state):
        result = self.confirmed_summary(state)
        result.pop('consultation_id')
        result.pop('patient_id')
        return dict(event_id=new_id(), **result)

    # 功能：创建本次问诊，准备背景和首问，后续轮次继续使用同一问诊编号。
    def start(self, body, notifications=None):
        consultation_id = body['consultation_id']
        set_stage('fetching_context')
        context = self.backend.context(consultation_id)
        initial = context.get('initial_measurements')
        state = dict(consultation_id=consultation_id, context=context, status='initializing',
                     last_event_sequence=0, last_activity_at=now(), pending_measurement=None,
                     latest_summary_version=None, safety=dict(level=None, alert_id=None,
                     requires_immediate_action=False, rationale=None), messages=[], measurements=[],
                     submissions=[], audit=[], corrections=[], questions={}, current_question_id=None,
                     summary_id=new_id(), summary_history=[], escalation_summary_status=None, internal_differential=None,
                     internal_differential_history=[], input_ids=[])
        state['startup_context_processing'] = True
        response = self.ask(state, self.engine.first_question(context))
        if initial is not None:
            submission = dict(mearsument_request_id=initial['collection_id'], outcome=initial['outcome'],
                              failure_reason=initial['failure_reason'], measurements=initial['measurements'])
            self.remember_ids(state, [item['measurement_id'] for item in submission['measurements']])
            state['submissions'].append(submission)
            state['measurements'].extend(dict(item, quality='unknown') for item in submission['measurements'])
            if hasattr(self.engine, 'on_context_measurements'):
                decision = self.engine.on_context_measurements(state, submission)
                if decision:
                    sources = [dict(type='measurement', measurement_id=item['measurement_id'],
                                    mearsument_request_id=initial['collection_id']) for item in submission['measurements']]
                    if decision.get('source_measurement_ids'):
                        sources = [source for source in sources if source['measurement_id'] in decision['source_measurement_ids']]
                    notices = notifications if notifications is not None else []
                    response = self.apply_decision(state, decision, sources, notices, initial['collection_id'])
                    if decision.get('notification_alert') and state['status'] != 'escalated':
                        self.notify_alert(state, decision['notification_alert'], sources, notices)
        # 危急升级优先；普通问诊核对患者背景，缺少本次测量不阻塞启动。
        if state['status'] != 'escalated':
            issues = prerequisite_issues(context)
            if issues:
                raise missing_prerequisites(issues)
            validate('ConsultationPrerequisites', context, dependency=True)
        if hasattr(self.engine, 'on_pre_intake_message'):
            state['pre_intake'] = dict(phase='checking', missing_checked=False, declined_metrics=[])
            response = pre_intake.advance(self, state, response, notifications)
            response = pre_intake.introduce_once(state, response)
        state.pop('startup_context_processing', None)
        return state, response

    # 功能：生成新的问题编号，保存当前问题并返回提问动作。
    def ask(self, state, question):
        question_id = new_id()
        state['status'] = 'interviewing'
        state['current_question_id'] = question_id
        state['questions'][question_id] = question
        return dict(consultation_id=state['consultation_id'], action='ask_question',
                    status='interviewing', question_id=question_id, question=question)

    # 功能：记录已使用的输入编号，阻止更换幂等键后重复提交同一事件。
    def remember_ids(self, state, ids):
        if len(ids) != len(set(ids)) or any(item in state['input_ids'] for item in ids):
            conflict('An input ID has already been used. Retry with the original Idempotency-Key.')
        state['input_ids'].extend(ids)

    # 功能：校验患者回答及当前问题关联，追加输入后调用问诊引擎。
    def message(self, state, body, notifications):
        if state['status'] not in ('interviewing', 'waiting_measurement', 'paused'):
            conflict('Patient answers cannot be submitted at the current stage.')
        reply_id = body['reply_to_question_id']
        if reply_id is not None and reply_id != state['current_question_id']:
            conflict('The answer does not reference the current question.')
        if not body['text'].strip():
            raise APIError(422, 'INVALID_REQUEST', 'The patient answer must not be empty.')
        self.remember_ids(state, [body['message_id']])
        state['messages'].append(body)
        last_question = state['questions'].get(reply_id) or (state.get('pending_measurement') or {}).get('reason')
        state['audit'].append(dict(question_id=reply_id, question=last_question,
                                   answer=body['text'], message_id=body['message_id'], answered_at=body['occurred_at']))
        state['last_activity_at'] = now()
        pre_response = pre_intake.handle_message(self, state, body, notifications)
        if pre_response is not None:
            return pre_response
        state['current_question_id'] = None
        pending = state['pending_measurement']
        if pending and explicitly_declines_pending_measurement(body['text']):
            # Accept a natural-language refusal as the structured declined
            # outcome. The original patient message remains the evidence.
            state['submissions'].append(dict(
                mearsument_request_id=pending['mearsument_request_id'],
                outcome='declined', failure_reason=body['text'], measurements=[]))
            state['pending_measurement'] = None
        decision = self.engine.on_message(state, body)
        if (state.get('pending_measurement') and decision.get('action') == 'explain_measurement'
                and pre_intake.measurement_reply_limit_reached(state, state['pending_measurement']['metrics'], body,
                    intent=decision.get('measurement_reply_intent'))):
            submission = pre_intake.defer_unresolved_measurements(state, state['pending_measurement']['metrics'], body)
            decision = self.engine.on_measurements(state, submission)
            decision = pre_intake.acknowledge_measurement_deferral(decision)
        sources = [dict(type='patient_message', message_id=body['message_id'], reply_to_question_id=reply_id)]
        if decision.get('safety_clarification'):
            return self.ask(state, decision['question'])
        if decision.get('source_turn_ids'):
            source_ids = {ref['source_id'] for turn in decision['source_turn_ids']
                          for ref in state['interview_data']['evidence'].get(turn, [])
                          if ref['kind'] == 'patient_message'}
            sources = [dict(type='patient_message', message_id=m['message_id'], reply_to_question_id=m['reply_to_question_id'])
                       for m in state['messages'] if m['message_id'] in source_ids]
        return self.apply_decision(state, decision, sources, notifications)

    # 功能：提交原始测量结果，检查任务和复测关联，再返回下一业务动作。
    def measurements(self, state, body, notifications):
        if state['status'] not in ('interviewing', 'waiting_measurement', 'paused'):
            conflict('Measurements cannot be submitted at the current stage.')
        pending = state['pending_measurement']
        task_id = body['mearsument_request_id']
        if task_id is not None and (not pending or task_id != pending['mearsument_request_id']):
            conflict('The measurement task does not exist or is no longer current.')
        readings = body['measurements']
        if task_id and not {item['metric'] for item in readings} <= set(pending['metrics']):
            conflict('Results must contain only metrics requested in the current task.')
        if body['outcome'] == 'completed' and task_id:
            if {item['metric'] for item in readings} != set(pending['metrics']):
                conflict('Completed results must cover every metric in the current task.')
        old = {item['measurement_id']: item for item in state['measurements']}
        repeat_links = pre_intake.repeat_measurement_links(state, pending) if pending and task_id else {}
        for item in readings:
            previous = item['repeat_of_measurement_id']
            if previous and (previous not in old or old[previous]['metric'] != item['metric']):
                conflict('A repeat must reference a previous reading of the same metric in this consultation.')
            if pending and task_id:
                if 'repeat_measurement_ids' in pending:
                    expected = repeat_links.get(item['metric'])
                    if previous != expected:
                        conflict('Each repeated metric must reference its assigned original reading; first-time metrics must use null.')
                elif pending['repeat_of_request_id'] and previous is None:
                    conflict('Repeat readings must include repeat_of_measurement_id.')
        self.remember_ids(state, [item['measurement_id'] for item in readings])
        state['submissions'].append(body)
        state['measurements'].extend(dict(item, quality='unknown') for item in readings)
        state['last_activity_at'] = now()
        if task_id:
            state['pending_measurement'] = None
        if (pending and body['outcome'] == 'declined'
                and task_id == pending['mearsument_request_id']
                and state.get('pre_intake', {}).get('phase') not in (None, 'ready', 'escalated')):
            # Structured refusal is already explicit; retain readings and continue.
            pre = state['pre_intake']
            state['submissions'][-1] = dict(body, declined_metrics=list(pending['metrics']))
            pre['declined_metrics'] = list(dict.fromkeys(pre.get('declined_metrics', []) + list(pending['metrics'])))
            pre.pop('refusal_metrics', None)
        was_paused = state['status'] == 'paused'
        if was_paused and hasattr(self.engine, 'screen_text'):
            decision = self.engine.on_measurements(state, body, continue_interview=False)
            if not decision or decision['action'] != 'enter_alert':
                numeric_decision = decision or {}
                if numeric_decision.get('action') == 'request_measurement':
                    self.apply_decision(state, numeric_decision, [], notifications, task_id)
                decision = dict(action='pause_safety')
                if numeric_decision.get('notification_alert'):
                    decision['notification_alert'] = numeric_decision['notification_alert']
        else:
            decision = self.engine.on_measurements(state, body)
        sources = [dict(type='measurement', measurement_id=item['measurement_id'], mearsument_request_id=task_id)
                   for item in readings]
        selected_ids = decision.get('source_measurement_ids')
        if selected_ids:
            sources = [source for source in sources if source['measurement_id'] in selected_ids]
        response = self.apply_decision(state, decision, sources, notifications, task_id)
        if decision.get('notification_alert') and state['status'] != 'escalated':
            self.notify_alert(state, decision['notification_alert'], sources, notifications)
        if state.get('pre_intake', {}).get('phase') not in (None, 'ready', 'escalated'):
            response = pre_intake.advance(self, state, response, notifications)
        return response

    # 功能：将引擎动作应用到当前问诊状态，并准备需要持久化的业务通知。
    def apply_decision(self, state, decision, sources, notifications, repeat_task_id=None):
        action = decision['action']
        base = dict(consultation_id=state['consultation_id'], action=action)
        if action == 'pause_safety':
            state['status'] = 'paused'
            state['current_question_id'] = None
            return dict(consultation_id=state['consultation_id'], action='close_conversation', status='paused',
                        reason_code='SAFETY_SCREEN_UNAVAILABLE', retryable=True,
                        message='Safety screening could not be completed. Automated interviewing is paused; please retry or request staff assistance.')
        if action == 'explain_measurement':
            task = state['pending_measurement']
            if task is None:
                conflict('The measurement task is no longer pending.')
            state['status'] = 'waiting_measurement'
            state['current_question_id'] = None
            task['reason'] = decision['reason']
            response = dict(
                base, action='request_measurement', status='waiting_measurement', **task
            )
            response['reason'] = decision['reason']
            return response
        if action == 'ask_question':
            if state['pending_measurement']:
                # Supplementary answers must not silently discard a pending measurement task.
                task = state['pending_measurement']
                if task['repeat_of_request_id'] is not None and repeat_task_id is None:
                    conflict('Submit the pending repeat-measurement results before adding a routine answer.')
                state['status'] = 'waiting_measurement'
                return dict(base, action='request_measurement', status='waiting_measurement', **task)
            return self.ask(state, decision['question'])
        if action == 'request_measurement':
            if state['pending_measurement']:
                conflict('Complete the current measurement task first.')
            repeat_of = decision.get('repeat_of_request_id')
            if repeat_of and repeat_of != repeat_task_id:
                conflict('Only a measurement response may request a repeat of the task just submitted.')
            task = dict(mearsument_request_id=new_id(), metrics=decision['metrics'], reason=decision['reason'],
                        repeat_of_request_id=repeat_of)
            if repeat_of:
                links = pre_intake.repeat_measurement_links(state, task)
                if set(links) != set(task['metrics']):
                    conflict('Every requested repeat must have an original reading in the submitted task.')
                task['repeat_measurement_ids'] = links
            state.setdefault('measurement_task_purposes', {})[task['mearsument_request_id']] = decision['reason']
            state['pending_measurement'] = task
            state['current_question_id'] = None
            state['status'] = 'waiting_measurement'
            return dict(base, status='waiting_measurement', **task)
        if action == 'generate_summary':
            if state['pending_measurement']:
                conflict('A measurement task is still pending.')
            state['status'] = 'summary_generating'
            return dict(base, status='summary_generating', message=SUMMARY_GENERATING)
        if action == 'enter_alert':
            alert_id = new_id()
            state['status'] = 'escalated'
            state['pending_measurement'] = None
            state['current_question_id'] = None
            if decision['level'] in ('L3', 'L4'):
                state['escalation_summary_status'] = 'pending'
            state['safety'] = dict(level=decision['level'], alert_id=alert_id,
                                   requires_immediate_action=decision['requires_immediate_action'], rationale=decision['reason'])
            notice = dict(alert_id=alert_id, detected_at=now(), level=decision['level'], reason=decision['reason'],
                          requires_immediate_action=decision['requires_immediate_action'], rule_version=decision['rule_version'],
                          alert_sources=sources, status='escalated', action='enter_alert')
            trace = dict(safety_origin=decision.get('safety_origin', 'local_rule'),
                         matched_rule_ids=decision.get('matched_rule_ids', []), rule_version=decision['rule_version'])
            notice.update(trace)
            state['safety'].update(trace)
            notifications.append(self.store.prepare_notification(state, 'alerts', notice, 'AlertNotice'))
            return dict(base, status='escalated', alert_id=alert_id, message=decision['reason'], level=decision['level'], **trace)
        raise APIError(503, 'ENGINE_INVALID_ACTION', 'The interview engine returned an unsupported action.')

    # 功能：处理最新总结版本的确认或修改，拒绝过期版本。
    def confirm(self, state, body, notifications):
        if (state['status'] != 'summary_pending_confirmation' or body['summary_id'] != state['summary_id']
                or body['summary_version'] != state['latest_summary_version']):
            conflict('Only the latest summary awaiting confirmation can be confirmed or revised.')
        if body['decision'] == 'confirm':
            state['status'] = 'completed'
            state['confirmation'] = body
            self.engine.on_summary_confirmed(state)
            notice = self.physician_summary_notice(state)
            notifications.append(self.store.prepare_notification(
                state, 'physician_summary', notice, 'PhysicianSummaryNotice'))
            action = 'close_conversation'
        else:
            state['corrections'].append(body)
            state['status'] = 'summary_revising'
            action = 'generate_summary'
        response = dict(consultation_id=state['consultation_id'], summary_id=state['summary_id'],
                        summary_version=state['latest_summary_version'], decision=body['decision'],
                        status=state['status'], action=action,
                        message=CLINICIAN_HANDOFF if body['decision'] == 'confirm' else SUMMARY_REVISING)
        state['confirmation_response'] = response
        return response

    # 功能：处理同版本患者反馈，返回确认、修改或澄清的结果。
    def summary_reply(self, state, body, notifications):
        """Interpret a spoken review; ambiguity never silently confirms a summary."""
        if (state['status'] != 'summary_pending_confirmation'
                or body['summary_id'] != state['summary_id']
                or body['summary_version'] != state['latest_summary_version']):
            conflict('Only the latest summary awaiting confirmation can be reviewed.')
        classify = getattr(self.engine, 'interpret_summary_reply', None)
        if classify is None:
            raise APIError(503, 'ENGINE_UNAVAILABLE', 'Summary reply interpretation is unavailable.')
        self.remember_ids(state, [body['message_id']])
        review = classify(state, body['text'])
        state['last_activity_at'] = now()
        state.setdefault('summary_replies', []).append(dict(body, decision=review.decision))
        if review.decision == 'clarify':
            return dict(consultation_id=state['consultation_id'], summary_id=state['summary_id'],
                        summary_version=state['latest_summary_version'], decision='clarify',
                        status=state['status'], action='clarify_summary', message=SUMMARY_CLARIFICATION)
        confirmation = dict(confirmation_id=body['message_id'], summary_id=body['summary_id'],
                            summary_version=body['summary_version'], decision=review.decision,
                            confirmed_at=body['occurred_at'], patient_text=body['text'],
                            corrections_context=body['text'] if review.decision == 'request_changes' else '')
        return self.confirm(state, confirmation, notifications)

    # 功能：检查问诊是否允许取消，清除待处理问题和测量并返回取消状态。
    def close(self, state, body, notifications):
        if state['status'] in ('completed', 'escalated'):
            conflict('Completed or escalated consultations retain their current state.')
        state['status'] = 'cancelled'
        state['close_reason'] = body['reason']
        state['pending_measurement'] = None
        state['current_question_id'] = None
        return dict(action='close_conversation', status='cancelled')

    # 功能：扫描待生成总结，按配置并发处理不同问诊。
    def generate_summaries(self):
        with self.store.read() as db:
            states = [self.store.load(db, row['id']) for row in db.execute('SELECT id FROM consultations').fetchall()]
        ids = [state['consultation_id'] for state in states if self.summary_pending(state)]
        if ids:
            with ThreadPoolExecutor(max_workers=self.summary_workers) as pool:
                list(pool.map(self.generate_summary, ids))

    # 功能：识别普通总结或已持久化的升级交接总结任务，支持重启后继续处理。
    def summary_pending(self, state):
        return state['status'] in ('summary_generating', 'summary_revising') or (
            state['status'] == 'escalated' and state.get('escalation_summary_status') == 'pending')

    # 功能：独占当前总结任务，在事务外生成内容，并在状态未变化时发布新版本。
    def generate_summary(self, consultation_id):
        # Only one generator per consultation, including overlapping background scans.
        with self.summary_locks.hold(consultation_id, blocking=False) as acquired:
            if not acquired:
                return
            with self.store.read() as db:
                state = self.store.load(db, consultation_id)
            if state is None or not self.summary_pending(state):
                return
            original = deepcopy(state)
            try:
                with self.activities.operation(consultation_id, 'summary') as metrics:
                    self.generate_summary_content(state, original, metrics)
            except Exception:
                log_event('summary_retry_pending', consultation_id=consultation_id, level=logging.WARNING)

    # 功能：在独立活动中生成总结，事务提交后记录状态变化，过期结果明确标记为丢弃。
    def generate_summary_content(self, state, original, metrics):
        consultation_id = state['consultation_id']
        set_stage('generating_summary')
        content, text = self.engine.summary(state)
        # Keep any legacy/model-supplied presentation out of unconfirmed drafts.
        content.pop('physician_summary', None)
        content.pop('patient_profile', None)
        handoff = original['status'] == 'escalated'
        # 医生文本与每个S/O版本在异步阶段一起准备，确认及查询阶段不做生成。
        physician_text = build_physician_summary_text(content, state)
        differential = None
        # Temporarily disabled for delivery. Preserve existing historical data.
        # if not handoff:
        #     try:
        #         differential = self.engine.internal_differential(state)
        #         differential['generated_at'] = now()
        #     except Exception as exc:
        #         differential = {
        #             'status': 'failed',
        #             'generated_at': now(),
        #             'error_type': type(exc).__name__,
        #         }
        with self.session_locks.hold(consultation_id), self.store.transaction() as db:
            if self.store.load(db, consultation_id) != original:
                log_event('summary_discarded', reason='state_changed')
                return  # Discard output if closure or another update changed the consultation.
            state['latest_summary_version'] = (state['latest_summary_version'] or 0) + 1
            if differential is not None:
                differential['summary_version'] = state['latest_summary_version']
                state.setdefault('internal_differential_history', []).append(differential)
                state['internal_differential'] = differential
            state['status'] = 'escalated' if handoff else 'summary_pending_confirmation'
            if handoff:
                state['escalation_summary_status'] = 'completed'
            preview = dict(event_id=new_id(), summary_id=state['summary_id'],
                           summary_version=state['latest_summary_version'],
                           completion_reason='safety_escalation' if handoff else 'intake_complete',
                           generated_at=now(), content=content,
                           confirmation_status='not_required' if handoff else 'pending_confirmation',
                           patient_confirmation_text='' if handoff else summary_review_text(text),
                           patient_id=state['context']['patient']['patient_id'], status=state['status'])
            record_summary_revision(state, preview, physician_text)
            telemetry = telemetry_payload(self.versions, state.pop('summary_trigger_request_id', None),
                                          metrics.started, metrics)
            if handoff:
                notice = dict(self.physician_summary_notice(state), telemetry=telemetry)
                self.store.notify(db, state, 'physician_summary', notice,
                                  'PhysicianSummaryNotice')
                preview['sequence'] = state['last_event_sequence']
            else:
                self.store.notify_patient_preview(db, state, preview, telemetry)
            self.store.save(db, state)
        log_event('consultation_state_changed', status_before=original['status'],
                  status_after=state['status'], summary_version=state['latest_summary_version'])

    # 功能：准备仅提示的风险通知，保留当前问诊阶段而不强制升级。
    def notify_alert(self, state, alert, sources, notifications):
        """Send an L2 notice without changing the current stage to escalated."""
        alert_id = new_id()
        if state['safety']['level'] in (None, 'L0', 'L1', 'L2'):
            state['safety'] = dict(level=alert['level'], alert_id=alert_id,
                                  requires_immediate_action=alert['requires_immediate_action'], rationale=alert['reason'])
        notice = dict(alert, alert_id=alert_id, detected_at=now(), alert_sources=sources, status=state['status'])
        notifications.append(self.store.prepare_notification(state, 'alerts', notice, 'AlertNotice'))

    # 功能：发送未随其他响应返回的异步状态变化或超时提醒。
    def notify_status(self, db, state, reason, since, message):
        """Entry point for timeout rules; do not duplicate changes already included in a response."""
        self.store.notify(db, state, 'status', dict(event_id=new_id(), status=state['status'], reason=reason,
                          since=since, occurred_at=now(), last_activity_at=state['last_activity_at'], message=message), 'StatusNotice')
        self.store.save(db, state)

    # 功能：依据已批准的非临床停止条件关闭问诊，并持久化独立停止通知。
    def stop_by_ai(self, db, state, reason, message):
        """Entry point for approved clarification rules; the demo does not stop automatically."""
        if state['status'] in ('completed', 'escalated', 'cancelled'):
            conflict('The consultation cannot be stopped by the AI at its current stage.')
        state['status'] = 'cancelled'
        state['pending_measurement'] = None
        state['current_question_id'] = None
        self.store.notify(db, state, 'close', dict(event_id=new_id(), action='close_conversation', status='cancelled',
                          reason=reason, message=message, occurred_at=now()), 'CloseNotice')
        self.store.save(db, state)
