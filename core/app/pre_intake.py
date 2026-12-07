"""Patient-visible baseline review before chief-concern collection.

No readings are inferred from dialogue. Actual values arrive through the
measurement endpoint; urgent safety decisions always take precedence.
"""
import math

BASELINE_METRICS = ('bp_systolic', 'bp_diastolic', 'spo2', 'heart_rate',
                    'temperature_c', 'height_cm', 'weight_kg')
LABELS = dict(bp_systolic='systolic blood pressure', bp_diastolic='diastolic blood pressure',
              spo2='oxygen level', heart_rate='pulse', temperature_c='temperature',
              height_cm='height', weight_kg='weight')
CHECKING_TEXT = 'Please wait while I check your initial measurements.'
INTRODUCTION = "Hello, I'm here to help collect information before you speak with the clinician."
MAX_MEASUREMENT_BARRIER_REPLIES = 2


def measurement_reply_limit_reached(state, metrics, body, *, intent):
    """Count explicit measurement barriers, never agreement or unclear dialogue."""
    # Old counters included unclear answers. Do not reuse them as barrier evidence.
    if state.get('measurement_followup_policy') != 'explicit_barriers_v1':
        if state.get('measurement_followup_attempts'):
            state['legacy_measurement_followup'] = dict(
                attempts=state['measurement_followup_attempts'],
                sources=state.get('measurement_followup_sources', {}))
        state['measurement_followup_attempts'] = {}
        state['measurement_followup_sources'] = {}
        state['measurement_followup_policy'] = 'explicit_barriers_v1'
    if intent not in ('refuse', 'confirm_refusal', 'decline', 'unavailable'):
        return False
    counts = state.setdefault('measurement_followup_attempts', {})
    sources = state.setdefault('measurement_followup_sources', {})
    for metric in metrics:
        ids = sources.setdefault(metric, [])
        if body['message_id'] not in ids:
            ids.append(body['message_id'])
            counts[metric] = counts.get(metric, 0) + 1
    return bool(metrics) and any(counts.get(metric, 0) >= MAX_MEASUREMENT_BARRIER_REPLIES for metric in metrics)


def defer_unresolved_measurements(state, metrics, body):
    """Record measurements not obtained after explicit barriers, never inferred refusal."""
    pending = state.get('pending_measurement') or {}
    repeat_of = pending.get('repeat_of_request_id')
    reason = ('Repeat readings' if repeat_of else 'Measurement readings') + ' not obtained after two replies reporting measurement barriers: ' + labels(metrics) + '.'
    submission = dict(mearsument_request_id=pending.get('mearsument_request_id'),
        outcome='not_completed', failure_reason=reason, measurements=[],
        unavailable_metrics=list(metrics), source_message_id=body['message_id'],
        source_message_ids=list(dict.fromkeys(mid for metric in metrics
            for mid in state.get('measurement_followup_sources', {}).get(metric, []))),
        followup_limit_reached=True, repeat_of_request_id=repeat_of)
    state['submissions'].append(submission)
    state['pending_measurement'] = None
    state['current_question_id'] = None
    state.setdefault('measurement_followup_notes', []).append(reason + (
        ' The original readings are retained; the requested repeat was not obtained.' if repeat_of else ''))
    if repeat_of and 'interview_data' in state:
        state['interview_data']['review_required'] = True
    return submission


def acknowledge_measurement_deferral(response):
    """One short transition, delivered in the actual API response."""
    field = {'ask_question': 'question', 'request_measurement': 'reason'}.get(response.get('action'))
    if field and response.get(field):
        response[field] = "That's okay. I've noted those readings are unavailable. " + response[field]
    return response


def introduce_once(state, response):
    """Introduce the assistant on the first conversational response only."""
    pre = state['pre_intake']
    if pre.get('introduction_sent') or response.get('action') not in ('ask_question', 'request_measurement'):
        return response
    pre['introduction_sent'] = True
    field = 'question' if response['action'] == 'ask_question' else 'reason'
    response[field] = INTRODUCTION + '\n\n' + response[field]
    if field == 'question':
        state['questions'][response['question_id']] = response[field]
    else:
        task = state['pending_measurement']
        task['reason'] = response[field]
        for turn in state.get('interview_data', {}).get('transcript', []):
            if turn.get('turn_id') == 'AM-' + task['mearsument_request_id']:
                turn['text'] = response[field]
    return response


def labels(metrics):
    return ', '.join(LABELS.get(metric, metric.replace('_', ' ')) for metric in metrics)


def repeat_measurement_links(state, task):
    """Resolve repeat provenance per metric, including persisted legacy tasks."""
    if not task.get('repeat_of_request_id'):
        return {}
    if 'repeat_measurement_ids' in task:
        return dict(task['repeat_measurement_ids'])
    original = next((s for s in reversed(state.get('submissions', []))
                     if s.get('mearsument_request_id') == task['repeat_of_request_id']), {})
    return {r['metric']: r['measurement_id'] for r in original.get('measurements', [])
            if r['metric'] in task['metrics']}


def task_reply(service, state, text, notifications):
    """Keep the same task open while replying to free text, without new consent gates."""
    if state.get('pending_measurement'):
        return service.apply_decision(state, dict(action='explain_measurement', reason=text),
                                      [], notifications)
    return service.ask(state, text)


def open_missing_task(service, state, metrics, notifications):
    pre = state['pre_intake']
    pre.update(phase='waiting_readings', missing_checked=True, missing_metrics=list(metrics))
    response = service.apply_decision(state, dict(action='request_measurement', metrics=list(metrics),
        reason="I don't have readings for your " + labels(metrics)
               + '. Staff can send the readings or help you measure them here. You may also decline.'),
        [], notifications)
    internal = state.get('interview_data')
    if internal is not None:
        internal['transcript'].append(dict(turn_id='AM-' + response['mearsument_request_id'],
                                          speaker='assistant', text=response['reason']))
    return response


def advance(service, state, response, notifications=None):
    """Keep safety/repeat actions, otherwise resolve missing readings once."""
    pre = state['pre_intake']
    if response.get('status') == 'escalated':
        pre['phase'] = 'escalated'
        return response
    if response.get('status') == 'paused':
        return response
    available = {r['metric'] for r in state['measurements']
                 if type(r.get('value')) in (int, float) and math.isfinite(r['value'])
                 and r.get('quality') != 'invalid'}
    declined = set(pre.get('declined_metrics') or [])
    missing = [metric for metric in BASELINE_METRICS if metric not in available and metric not in declined]
    if response.get('action') == 'request_measurement':
        pre['phase'] = 'waiting_readings'
        task = state['pending_measurement']
        if task.get('repeat_of_request_id'):
            repeat_links = repeat_measurement_links(state, task)
            repeated = list(repeat_links) if repeat_links else list(task['metrics'])
            task['reason'] = ('Your ' + labels(repeated)
                              + (' reading needs' if len(repeated) == 1 else ' readings need')
                              + ' to be checked again.')
            other_missing = ([metric for metric in missing if metric not in task['metrics']]
                             if not pre.get('missing_checked') else [])
            if other_missing:
                if set(repeated) != set(repeat_links):
                    from .contract import APIError
                    raise APIError(503, 'REPEAT_PROVENANCE_UNAVAILABLE',
                                   'Original reading IDs are required before creating a mixed measurement task.')
                task['repeat_measurement_ids'] = repeat_links
                task['metrics'] = list(dict.fromkeys(task['metrics'] + other_missing))
                pre.update(missing_checked=True, missing_metrics=list(other_missing))
                task['reason'] += (" I also don't have readings for your " + labels(other_missing)
                                   + '. Please ask the staff to help repeat those readings and take the missing measurements. '
                                   'Let me know when you have finished.')
            else:
                task['reason'] += ' Please ask the staff to help you repeat ' + ('it.' if len(repeated) == 1 else 'them.')
        else:
            task['reason'] = 'Please ask the staff to help record your ' + labels(task['metrics']) + '.'
        response.update(task)
        internal = state.get('interview_data')
        if internal is not None:
            turn_id = 'AM-' + task['mearsument_request_id']
            if not any(t.get('turn_id') == turn_id for t in internal['transcript']):
                internal['transcript'].append(dict(turn_id=turn_id, speaker='assistant', text=task['reason']))
        return response
    if missing and not pre.get('missing_checked'):
        return open_missing_task(service, state, missing, notifications if notifications is not None else [])
    pre['phase'] = 'ready'
    if pre.get('chief_concern') and hasattr(service.engine, 'continue_from_pre_intake'):
        decision = service.engine.continue_from_pre_intake(state)
        if pre.get('declined_metrics') and decision.get('action') == 'ask_question':
            decision['question'] = ("I've recorded that you declined " + labels(pre['declined_metrics'])
                                    + '. ' + decision['question'])
        return service.apply_decision(state, decision, [], notifications if notifications is not None else [])
    # Being accepted by safety rules is not a guarantee that every value is normal.
    pre['completion_notice'] = "I've checked the available readings."
    question = service.engine.first_question(state['context'])
    if state['measurements']:
        question = 'Your measurements have been recorded. Please tell me what health problem you have today.'
    if pre.get('declined_metrics'):
        question = ("Thank you. I've recorded that you declined " + labels(pre['declined_metrics'])
                    + '.\n\nPlease tell me what health problem you have today.')
    return service.ask(state, question)


def handle_message(service, state, body, notifications):
    pre = state.get('pre_intake')
    if not pre or pre['phase'] in ('ready', 'escalated'):
        return None
    # Resume an older missing-reading conversation without waiting for "okay".
    if not state.get('pending_measurement') and (pre.get('missing_metrics') or pre.get('refusal_metrics')):
        previous_phase = pre['phase']
        open_missing_task(service, state, pre.get('missing_metrics') or pre['refusal_metrics'], notifications)
        if previous_phase == 'confirm_refusal':
            pre['phase'] = previous_phase  # Interpret a reply to the old confirmation correctly.
    decision = service.engine.on_pre_intake_message(state, body)
    if decision.get('action') != 'pre_intake_reply':
        if decision.get('safety_clarification'):
            return task_reply(service, state, decision['question'], notifications)
        sources = [dict(type='patient_message', message_id=body['message_id'],
                        reply_to_question_id=body.get('reply_to_question_id'))]
        response = service.apply_decision(state, decision, sources, notifications)
        if response.get('status') == 'escalated':
            pre['phase'] = 'escalated'
        return response
    intent = decision['intent'] if decision.get('confidence', 0) >= .85 else 'other'
    pending = state.get('pending_measurement')
    metrics = pre.get('refusal_metrics') or (pending['metrics'] if pending else pre.get('missing_metrics', []))
    limit_reached = measurement_reply_limit_reached(state, metrics, body, intent=intent)
    if intent == 'unavailable' and limit_reached:
        defer_unresolved_measurements(state, metrics, body)
        pre['missing_checked'] = True
        pre.pop('refusal_metrics', None)
        response = advance(service, state, {}, notifications)
        response = acknowledge_measurement_deferral(response)
        if response.get('action') == 'ask_question' and state.get('current_question_id'):
            state['questions'][state['current_question_id']] = response['question']
        return response
    if intent == 'refuse' or (pre['phase'] == 'confirm_refusal' and intent == 'confirm_refusal'):
        state['submissions'].append(dict(mearsument_request_id=pending['mearsument_request_id'] if pending else None,
            outcome='declined', failure_reason='Patient declined ' + labels(metrics) + ': ' + body['text'],
            measurements=[], declined_metrics=metrics, source_message_id=body['message_id']))
        state['pending_measurement'] = None
        pre['declined_metrics'] = list(dict.fromkeys(pre.get('declined_metrics', []) + metrics))
        pre.pop('refusal_metrics', None)
        return advance(service, state, {}, notifications)
    if intent == 'measure':
        pre.pop('refusal_metrics', None)
        if pending:
            pre['phase'] = 'waiting_readings'
            return service.apply_decision(state, dict(action='explain_measurement',
                reason="Thank you. I'll wait for the staff to send the readings."), [], notifications)
        task = dict(action='request_measurement', metrics=metrics,
                    reason='Please ask the staff to send or measure your ' + labels(metrics) + '.')
        response = service.apply_decision(state, task, [], notifications)
        return advance(service, state, response, notifications)
    if intent == 'unavailable':
        return task_reply(service, state, 'Could the onsite staff help you take these measurements?', notifications)
    reply = decision['reply']
    if pre['phase'] == 'confirm_refusal':
        reply += ' Would you like to skip these measurements and continue, or have them taken?'
    return task_reply(service, state, reply, notifications)
