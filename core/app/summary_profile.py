"""Source-linked summary overrides; never overwrite backend registration or safety state."""
import re


def known_profile_report(fact, field, value):
    return (fact.status.value == 'reported' or
            (field=='pregnancy_status' and value=='not_pregnant' and fact.status.value=='denied'))


def profile_corrections(state, summary):
    data = state.get('interview_data') or {}
    evidence = data.get('evidence') or {}
    order = {turn['turn_id']: i for i, turn in enumerate(data.get('transcript') or [])}
    candidates, rejected = {}, []
    for i, fact in enumerate(summary.facts):
        field, value = fact.corrects_profile_field, fact.corrected_profile_value
        if field is None and value is None:
            continue
        refs = [ref for turn in fact.source_turn_ids for ref in evidence.get(turn, [])]
        valid = (field is not None and value is not None and known_profile_report(fact,field,value)
                 and fact.category != 'objective' and fact.source_turn_ids
                 and all(evidence.get(turn) for turn in fact.source_turn_ids)
                 and any(ref.get('kind') in {'patient_message', 'patient_correction'} for ref in refs))
        if valid:
            value = value.strip()
            if field == 'age':
                valid = bool(re.fullmatch(r'\d+', value))
                if valid:
                    value = int(value)
            elif field == 'sex':
                valid = value in {'F', 'M', 'other', 'not_provided'}
            else:
                valid = value in {'pregnant', 'not_pregnant', 'not_applicable', 'prefer_not_to_say'}
        if not valid:
            rejected.append(dict(fact_index=i, field=field, reason='invalid_or_unverified_profile_correction'))
            continue
        # Persisted transcript order wins; newly appended C turns follow the
        # intake. Never use fact-list order to decide which correction is newer.
        rank = max(order.get(turn, len(order) + int(turn[1:]) if re.fullmatch(r'C\d+', turn) else -1)
                   for turn in fact.source_turn_ids if any(ref.get('kind') in
                       {'patient_message', 'patient_correction'} for ref in evidence.get(turn, [])))
        candidates.setdefault(field, []).append(dict(field=field, value=value, rank=rank,
            fact_index=i, source_turn_ids=list(fact.source_turn_ids), source_refs=refs))
    accepted = []
    for field, items in candidates.items():
        latest = [item for item in items if item['rank'] == max(row['rank'] for row in items)]
        if len({item['value'] for item in latest}) != 1:
            rejected.append(dict(field=field, reason='conflicting_profile_corrections'))
        else:
            accepted.append({key: value for key, value in latest[0].items() if key != 'rank'})
    return accepted, rejected
