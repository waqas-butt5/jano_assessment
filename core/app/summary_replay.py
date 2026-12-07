"""Select saved primary evidence for an offline summary-only replay."""
from copy import deepcopy
from datetime import datetime


def _time(value):
    return datetime.fromisoformat(str(value).replace('Z', '+00:00')) if value else None


def prepare_replay_state(original, *, include_summary_corrections=False):
    """Do not mutate the saved conversation or feed generated summaries back in."""
    state = deepcopy(original)
    data = state['interview_data']
    history = original.get('summary_history') or []
    first = min(history, key=lambda item: item.get('summary_version', 0)) if history else {}
    cutoff = None if include_summary_corrections else _time(first.get('generated_at'))
    transcript = data.get('transcript') or []
    evidence = data.get('evidence') or {}
    selected = []
    for turn in transcript:
        refs = evidence.get(turn.get('turn_id'), [])
        correction = (str(turn.get('turn_id', '')).startswith('C')
                      or any(ref.get('kind') == 'patient_correction' for ref in refs))
        times = [_time(ref.get('occurred_at')) for ref in refs if ref.get('occurred_at')]
        if turn.get('measured_at'):
            times.append(_time(turn['measured_at']))
        if not include_summary_corrections and (correction or (cutoff and any(t > cutoff for t in times))):
            break
        selected.append(turn)
    if len(selected) < len(transcript):
        # A clarification question after the first summary is not part of the
        # original intake just because it precedes the first correction answer.
        while selected and selected[-1].get('speaker') == 'assistant':
            selected.pop()
    allowed_turns = {turn.get('turn_id') for turn in selected}
    selected_refs = {ref.get('source_id') for key,refs in evidence.items() if key in allowed_turns for ref in refs}
    if not include_summary_corrections:
        state['corrections'] = []
        state['audit'] = [entry for entry in state.get('audit', [])
                          if not cutoff or not entry.get('answered_at') or _time(entry['answered_at']) <= cutoff]
        state['measurements'] = [reading for reading in state.get('measurements', [])
            if (not cutoff or (_time(reading.get('measured_at')) <= cutoff if reading.get('measured_at')
                else reading.get('measurement_id') in selected_refs))]
        reading_ids = {reading.get('measurement_id') for reading in state['measurements']}
        state['submissions'] = [item for item in state.get('submissions', [])
            if (item.get('measurements') and all(r.get('measurement_id') in reading_ids for r in item['measurements']))
            or 'AM-' + str(item.get('mearsument_request_id')) in allowed_turns]
        data['evidence'] = {key:refs for key,refs in evidence.items()
            if key in allowed_turns or (key.startswith('R:') and not any(ref.get('kind') == 'patient_correction' for ref in refs))}
    data['transcript'] = selected
    data.pop('current_summary', None)
    data.pop('summary_mapping_audit', None)
    # History stays in the source database, not in the regeneration input copy.
    state['summary_history'] = []
    details = dict(scope='full_conversation' if include_summary_corrections else 'original_intake',
                   original_intake_cutoff=first.get('generated_at') if cutoff else None,
                   included_turn_ids=[turn.get('turn_id') for turn in selected],
                   excluded_turn_ids=[turn.get('turn_id') for turn in transcript if turn.get('turn_id') not in allowed_turns],
                   previous_summaries_supplied_to_model=False,
                   summary_corrections_included=include_summary_corrections)
    return state, details
