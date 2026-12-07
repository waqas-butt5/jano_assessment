"""Readable S/O handoff from verified package facts; no new LLM or diagnostic call."""
from collections import OrderedDict
from datetime import datetime
import re

from core.interview.measurement_display import ALIASES, LABELS, format_measurements
from core.interview.summary_presentation import without_closing_filler, is_empty_record_placeholder

HISTORY_SECTIONS = (
    ('chief_complaint', 'Chief complaint'),
    ('history_of_present_illness', 'History of present illness'),
    ('pertinent_negatives', 'Pertinent negatives'),
    ('past_medical_history', 'Past medical and surgical history'),
    ('social_exposure_diet', 'Social, exposure and diet history'),
    ('family_history', 'Family history'),
    ('medications', 'Medications'),
    ('allergies', 'Allergies'),
    ('ob_history', 'Obstetric and gynecologic history'),
)
RECORD_FIELDS = {
    'conditions': ('condition_id', ('name', 'start_date', 'end_date', 'status')),
    'medications': ('medication_id', ('name', 'dose', 'frequency', 'start_date', 'end_date', 'status')),
    'allergies': ('allergy_id', ('substance', 'reaction', 'severity', 'start_date', 'end_date', 'status')),
    'recent_consultations': ('consultation_id', ('visit_datetime', 'visit_type', 'chief_complaint', 'status')),
    'lab_results': ('lab_result_id', ('test_name', 'value', 'value_text', 'unit', 'reference_low',
                                    'reference_high', 'is_abnormal', 'collected_at', 'result_date', 'status')),
}


# 功能：按摘要版本保存结构化草稿和已准备的医生文本。
def record_summary_revision(state, preview, physician_text):
    package = dict(summary_id=preview['summary_id'], summary_version=preview['summary_version'],
                   generated_at=preview['generated_at'], physician_summary_text=physician_text)
    state.setdefault('physician_summary_history', []).append(package)
    state['physician_summary_package'] = package
    state['summary_history'].append(preview)


def redact_identity(text, patient):
    text = str(text)
    for key in ('name', 'full_name', 'date_of_birth', 'dob', 'birth_date'):
        value = patient.get(key)
        if isinstance(value, str) and len(value.strip()) >= 3:
            text = re.sub(r'(?<!\w)' + re.escape(value.strip()) + r'(?!\w)', '[omitted]', text, flags=re.I)
    # These labels are not part of the clinician output, even in dated records.
    return '\n'.join(line for line in text.splitlines()
                     if not re.match(r'^\s*(?:patient\s+name|name|date\s+of\s+birth|dob)\s*:', line, re.I))


def patient_profile(state, content):
    context = state.get('context') or {}
    patient = context.get('patient') or {}
    profile = dict(age=patient.get('age'), gender=patient.get('sex'),
                   pregnancy_status=patient.get('pregnancy_status'),
                   visit_type=(context.get('todays_visit') or {}).get('visit_type'), records=[])
    if profile['visit_type'] == 'follow_up':
        profile['visit_type'] = 'returning'  # Legacy input, not a clinical follow-up claim.
    # Summary-only projection: original registration and its audit are unchanged.
    for correction in ((state.get('interview_data') or {}).get('summary_display_policy') or {}).get('profile_corrections', []):
        key = 'gender' if correction['field'] == 'sex' else correction['field']
        if key in {'age', 'gender', 'pregnancy_status'}:
            profile[key] = correction['value']
    availability = context.get('availability') or {}
    for category, (id_field, fields) in RECORD_FIELDS.items():
        if availability.get(category) != 'available':
            continue
        for record in context.get(category) or []:
            if record.get('status') == 'entered_in_error' or not record.get(id_field):
                continue
            values = {key: record[key] for key in fields if record.get(key) is not None}
            if not values:
                continue
            profile['records'].append(dict(category=category, source_id=record[id_field],
                recorded_at=record.get('recorded_at') or record.get('visit_datetime') or record.get('result_date'),
                version=record.get('version'),
                text=redact_identity('; '.join(f'{key.replace("_", " ")}: {value}' for key, value in values.items()), patient)))
    # Include selected, source-linked documentary facts, not entire documents or
    # historical transcripts; do not carry superseded claims into today's text.
    superseded = {f.get('supersedes_fact_id') for f in content.get('facts', []) if f.get('supersedes_fact_id')}
    for fact in content.get('facts', []):
        if fact['fact_id'] in superseded:
            continue
        for ref in fact.get('source_refs', []):
            if ref.get('kind') == 'record' and ref.get('record_table') == 'documents':
                profile['records'].append(dict(category='documented_history', source_id=ref['source_id'],
                    recorded_at=ref.get('occurred_at'), version=ref.get('version'),
                    text=redact_identity(fact['value'], patient)))
    return profile


def objective_paragraphs(readings, *, include_provenance=True):
    """Keep repeat readings adjacent, with original units, source and time."""
    groups = OrderedDict()
    for reading in readings:
        metric = ALIASES.get(reading.get('metric'), reading.get('metric'))
        if metric in ('bp_systolic', 'bp_diastolic'):
            metric = 'blood_pressure'
        groups.setdefault(metric, []).append(reading)
    paragraphs = []
    for values in groups.values():
        if not include_provenance:
            paragraphs.append(format_measurements(values) + '.')
            continue
        provenance = []
        for item in values:
            phase = 'repeat' if item.get('repeat_of_measurement_id') else 'recorded'
            parts = [phase, 'source ' + str(item.get('source') or 'not recorded'),
                     'time ' + str(item.get('measured_at') or 'not recorded')]
            if item.get('repeat_of_measurement_id'):
                parts.append('repeat of ' + str(item['repeat_of_measurement_id']))
            if item.get('device_id'):
                parts.append('device ' + str(item['device_id']))
            text = ', '.join(parts)
            if text not in provenance:
                provenance.append(text)
        paragraphs.append(format_measurements(values) + ' [' + '; '.join(provenance) + '].')
    return paragraphs


OPERATIONAL_NOTES = {
    'Presentation-only summary defects were repaired locally.',
    'Summary provenance mapping required local fact-level repair; details were retained in the internal summary mapping audit.',
}
PENDING_STATUSES = {'unknown', 'unavailable', 'not_asked', 'declined'}


def _unique(texts):
    """Remove exact display duplicates, never merge clinically similar claims."""
    seen = set()
    result = []
    for text in texts:
        key = ' '.join(text.split()).rstrip('.')
        if key and key not in seen:
            seen.add(key)
            result.append(text)
    return result


def _record_display_date(value):
    """Show the source's calendar date, preserving full precision in JSON."""
    if not value:
        return 'not recorded'
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text.replace('Z','+00:00')).date().isoformat()
    except ValueError:
        return text  # Preserve unfamiliar/partial dates rather than invent one.


def _additional_record_lines(content, policy, represented_ids, represented_texts, patient):
    """Render selected current facts, never dump raw longitudinal records.

    The model selects clinical relevance during summary extraction. Fact/source
    identities, not keyword similarity, prevent a second copy of a history item.
    Legacy packages without a current-fact selection do not acquire new prose
    merely because their backend contains additional records.
    """
    selected = set(policy.get('current_summary_fact_ids') or [])
    superseded = {fact.get('supersedes_fact_id') for fact in content.get('facts', [])
                  if fact.get('supersedes_fact_id')}
    seen = {' '.join(text.split()).rstrip('.').casefold() for text in represented_texts}
    record_entries = set()
    lines = []
    for fact in content.get('facts', []):
        fid = fact['fact_id']
        if (fid not in selected or fid in represented_ids or fid in superseded
                or fact.get('status') in PENDING_STATUSES | {'disputed'}):
            continue
        refs = fact.get('source_refs') or []
        if not refs or any(ref.get('kind') != 'record' for ref in refs):
            continue
        if all(ref.get('record_table') == 'patients' for ref in refs):
            continue  # Registration belongs in Patient profile, not extra records.
        text = without_closing_filler(_clean_statement(fact.get('value') or '', patient))
        text = re.sub(r'^documented[ _]history\s*:\s*', '', text, flags=re.I)
        key = ' '.join(text.split()).rstrip('.').casefold()
        if not text or key in seen or is_empty_record_placeholder(text):
            continue
        dates = _unique([_record_display_date(ref.get('occurred_at')) for ref in refs])
        entry = (key, tuple(dates))
        if entry in record_entries:
            continue
        record_entries.add(entry)
        lines.append(text.rstrip('.') + ' [record date ' + ', '.join(dates) + '].')
    return lines


def _clean_statement(text, patient):
    from .summary_mapping import _visible_text
    value = redact_identity(_visible_text(str(text)), patient).strip()
    # The Subjective heading supplies patient attribution. Never remove denials,
    # uncertainty, quantities, dates, dose names or conditional language.
    value = re.sub(r'^(?:The )?[Pp]atient (?:reports|states|says)(?: that)?\s+', '', value)
    # Remove summary meta-framing, never the symptoms/time inside the frame.
    value = re.sub(r'(?i)\b(?:the )?patient (?:identifies|summarizes|describes)\s+([^.!?]+?)\s+as\s+'
        r'(?:(?:her|his|their)\s+)?(?:the\s+)?main(?: current)? (?:concerns?|symptoms?|problems?)\b(?=\s*(?:[.;!?]|$))', r'\1', value)
    value = re.sub(r'(?i),?\s+\b(?:these|this|they)\s+(?:is|are)\s+'
        r'(?:(?:her|his|their)\s+)?(?:the\s+)?main(?: current)? (?:concerns?|symptoms?|problems?)\b(?=\s*(?:[.;!?]|$))', '', value)
    value = re.sub(r'(?i),\s*(?:the\s+)?main(?: current)? (?:concerns?|symptoms?|problems?)\s*([.!?]?)$', r'\1', value)
    value = re.sub(r'(?i)\s+(?:is|are)\s+(?:a |an |the )?main accompanying concerns?\b(?=\s*(?:[.;!?]|$))', '', value)
    # Hypothetical future clinician actions are not factual S/O. Keep actual
    # past recommendations and patient requests, including 'may have' history.
    value = re.sub(r',?\s+and (?:the )?(?:clinician|doctor) (?:may|might|could) (?!have\b)[^.!?]*', '', value, flags=re.I)
    value = re.sub(r'^Patient characterizes the symptom as\s+', 'Describes the symptom as ', value)
    value = re.sub(r'^Patient summarizes (?:her|his|their) main concerns as\s+', 'Main concerns: ', value)
    value = re.sub(r'^Patient (denies|drinks|was|could|has|takes|uses)\b',
                   lambda match: match[1][0].upper() + match[1][1:], value)
    # Capitalize only a small set of prose starters; never change drug names,
    # abbreviations or case-sensitive units (e.g. mU versus MU).
    value = re.sub(r'^(her|his|he|she|no|over|feeling|longstanding|unintentional)\b',
                   lambda match: match[1][0].upper() + match[1][1:], value)
    # These are symptom synonyms, not disease interpretations. In particular,
    # subjective palpitations do not establish measured tachycardia.
    value = re.sub(r'\bpainful,\s*(stinging|burning)\s+urination\b',
        lambda match: ('Dysuria' if match.start()==0 else 'dysuria') + ' (' + match[1] + ')', value, flags=re.I)
    for pattern, term in ((r'\b(?:painful urination|pain (?:on|with|during) urination)\b', 'dysuria'),
                          (r'\b(?:racing heart|heart racing)\b', 'palpitations')):
        value = re.sub(pattern, lambda match: term.capitalize() if match.start() == 0 else term,
                       value, flags=re.I)
    # A source may already contain the symptom term and its plain synonym.
    # Normalization must not leave a redundant "Dysuria (dysuria)" echo.
    value = re.sub(r'\b(dysuria|palpitations)\s*\(\1\)',
                   lambda match: match[1], value, flags=re.I)
    return value


def _join(texts):
    return ' '.join(text if text.endswith(('.', '!', '?')) else text + '.' for text in _unique(texts))


def _safety_text(text, patient):
    value = _clean_statement(text, patient)
    # Translate known operational tags, never discard a clinical qualifier in
    # brackets (or the urgency/confirmation timing carried by a known tag).
    tag = re.match(r'^\[([^\]]+)\]\s*', value)
    marker = ''
    if tag and tag[1] in {'review', 'review_after_confirmation',
                         'prompt_review_after_confirmation',
                         'prompt_obstetric_review_after_confirmation',
                         'urgent_after_confirmation'}:
        marker = tag[1].replace('_', ' ').capitalize() + ' — '
        value = value[tag.end():]
    for prefix in ('Device safety flag: ', 'Device clinical finding: ', 'Unresolved safety screen item: '):
        if value.startswith(prefix):
            value = value[len(prefix):]
    # Strip a rule identifier, not a metric label such as pulse_rate: 110.
    match = re.match(r'^([A-Za-z][A-Za-z0-9_]*):\s*(.+)$', value)
    if match and re.fullmatch(r'(?:(?:adult|adolescent|pediatric|pregnancy|infant|newborn)_[A-Za-z0-9_]+|(?:RF|UF)\d+)', match[1]):
        value = match[2]
    metric_labels = {**LABELS, **{old: LABELS.get(new, new) for old, new in ALIASES.items()}}
    for old, new in metric_labels.items():
        value = re.sub(r'\b' + old + r'\b', new, value)
    return marker + value


def _verification_lines(texts):
    """Group explicit '... unknown' items, preserving their complete wording."""
    lines, unknown = [], []
    for text in _unique(texts):
        match = re.fullmatch(r'(.+?) unknown\.?', text, flags=re.I)
        if match and not re.search(r'\s—\s|:\s',text):
            unknown.append(text)
        else:
            lines.append(text)
    if unknown:
        lines.insert(0, 'Recorded information gaps: ' + _join(unknown))
    return lines


def _semantic_subjective_items(key, items, policy, facts):
    """Use source-linked merged prose for display only; leave S/O and facts intact."""
    current_ids = {fid for item in items for fid in item.get('fact_ids', [])}
    groups, covered = [], set()
    for group in policy.get('physician_display_groups') or []:
        refs = group.get('fact_ids') or []
        if (group.get('category') == key and refs and not covered.intersection(refs)
                and set(refs) <= current_ids and all(fid in facts
                    and facts[fid].get('field_path') == 'subjective.' + key
                    for fid in refs)):
            groups.append(dict(text=group['text'],fact_ids=refs))
            covered.update(refs)
    return groups + [item for item in items if not item.get('fact_ids')
                    or not set(item['fact_ids']) <= covered]


def _render_clinical_text(content, state, profile):
    """Compact main view; full wording/provenance remains in the structured S/O."""
    patient = (state.get('context') or {}).get('patient') or {}
    sex = {'F': 'female', 'M': 'male', 'not_provided': 'not provided', 'not provided': 'not provided'}
    parts = []
    if profile['age'] is not None:
        parts.append('Age: ' + str(profile['age']) + ' years')
    if profile['gender'] is not None:
        parts.append('Sex: ' + sex.get(profile['gender'], str(profile['gender'])))
    if profile['visit_type']:
        parts.append('Visit type: ' + str(profile['visit_type']).replace('_', ' '))
    if profile['pregnancy_status']:
        parts.append('Pregnancy status: ' + str(profile['pregnancy_status']).replace('_', ' '))
    lines = ['## Patient profile', '']
    lines += ['- ' + part for part in parts] or ['- Not documented.']
    corrections = ((state.get('interview_data') or {}).get('summary_display_policy') or {}).get('profile_corrections', [])
    if corrections:
        lines.append('- Registration details corrected by patient: '
                     + ', '.join(item['field'].replace('_', ' ') for item in corrections) + '.')
    lines += ['', '## Subjective', '']
    facts = {fact['fact_id']: fact for fact in content.get('facts', [])}
    empty_documented_values = {fact['value'] for fact in facts.values()
        if fact.get('status')=='documented' and is_empty_record_placeholder(fact.get('value') or '')}
    superseded = {fact.get('supersedes_fact_id') for fact in facts.values()
                  if fact.get('supersedes_fact_id')}
    pending = OrderedDict()
    conflicts = []
    conflict_ids = set()
    pending_originals = set()
    displayed = set()
    represented_ids = set()
    represented_texts = []
    display_policy = (state.get('interview_data') or {}).get('summary_display_policy') or {}
    routine_ids = set(display_policy.get('routine_gap_fact_ids') or [])
    # Only source-reviewed profile-only units may be represented solely in
    # Patient profile. Legacy combined correction facts can contain history
    # and must remain visible rather than silently losing that history.
    profile_ids = set(display_policy.get('profile_only_fact_ids') or [])
    subjective = content.get('subjective') or {}
    # Populate each collected category independently. Legacy cross-category
    # display groups cannot move negatives or medications back into the HPI.
    for key, label in HISTORY_SECTIONS:
        current = []
        first_current_refs = []
        items = subjective.get(key, [])
        items = _semantic_subjective_items(key, items, display_policy, facts)
        for item in items:
            refs = item.get('fact_ids') or []
            if refs and all(fid in superseded for fid in refs):
                continue
            if refs and set(refs) <= profile_ids:
                continue  # Already represented, with correction attribution, in Patient profile.
            text = without_closing_filler(_clean_statement(item.get('text') or '', patient))
            if not text:
                continue
            statuses = {facts[fid].get('status') for fid in item.get('fact_ids', []) if fid in facts}
            if statuses=={'documented'} and (
                    (refs and all(fid in facts and facts[fid].get('value') in empty_documented_values for fid in refs))
                    or (not refs and is_empty_record_placeholder(text))):
                continue  # Availability metadata is not a clinical history finding.
            if (refs and all(fid in routine_ids for fid in refs)
                    and statuses and statuses <= PENDING_STATUSES):
                continue
            identity = (key, ' '.join(text.split()), tuple(sorted(statuses)))
            if identity in displayed:
                continue
            displayed.add(identity)
            represented_ids.update(refs)
            represented_texts += [text] + [facts[fid]['value'] for fid in refs if fid in facts]
            if 'disputed' in statuses:
                conflicts.append(text)
                conflict_ids.update(refs)
            elif statuses.intersection(PENDING_STATUSES):
                status = ', '.join(sorted(statuses.intersection(PENDING_STATUSES)))
                # Uncertainty and refusal remain explicit, but are not repeated
                # in every clinical paragraph and again in the handoff list.
                pending.setdefault((label, status), []).append(text)
                pending_originals.update(facts[fid]['value'] for fid in refs if fid in facts and facts[fid].get('value'))
            else:
                if statuses == {'documented'}:
                    text = 'Existing record: ' + text
                elif statuses == {'denied'} and not re.match(r'^(?:No\b|Denies\b|Denied\b|(?:Currently|Previously) (?:denies|denied)\b|(?:The )?Patient(?:(?: currently| previously))? (?:denies|denied)\b|(?:She|He|They) (?:denies|deny|denied)\b)', text, re.I):
                    text = 'Denied: ' + text
                if not current:
                    first_current_refs = refs
                current.append(text)
        if current:
            if key == 'history_of_present_illness' and not set(first_current_refs).intersection(
                    display_policy.get('physician_hpi_onset_fact_ids') or []):
                orientation = display_policy.get('physician_hpi_orientation') or {}
                refs = orientation.get('fact_ids') or []
                # A display-only orientation reuses an already sourced current
                # chief concern verbatim. Never guess a symptom or onset, mix
                # source categories, or mutate canonical facts/S/O to polish prose.
                chief_ids = {fid for item in subjective.get('chief_complaint', [])
                             for fid in item.get('fact_ids', [])}
                if refs and set(refs) <= chief_ids and all(fid in facts and facts[fid].get('field_path') == 'subjective.chief_complaint'
                        and facts[fid].get('value') == orientation.get('text')
                        and facts[fid].get('status') == 'reported' and fid not in superseded for fid in refs):
                    opening = _clean_statement(orientation['text'], patient)
                    if opening and not current[0].startswith(opening.rstrip('.')):
                        current.insert(0, opening)
            lines.append('- ' + label + ': ' + _join(current))
    if lines[-1] == '':
        lines.append('- No subjective details available for the main narrative; see the verification items below.')

    lines += ['', '## Objective', '']
    lines += ['- ' + text for text in objective_paragraphs(content.get('objective') or [], include_provenance=False)] or ['- No verified measurement results available.']
    selected = set(display_policy.get('current_summary_fact_ids') or [])
    for fact in facts.values():
        refs = fact.get('source_refs') or []
        if (fact['fact_id'] in selected and fact.get('field_path')=='objective'
                and fact['fact_id'] not in superseded and refs
                and all(ref.get('kind')=='record' and ref.get('record_table')=='consultations'
                        and ref.get('source_id')==state.get('consultation_id')
                        and re.fullmatch(r'interview_data\.transcript\[\d+\]\.text',
                                         ref.get('field_path') or '') for ref in refs)):
            text = _clean_statement(fact['value'],patient)
            transcript = (state.get('interview_data') or {}).get('transcript') or []
            for ref in refs:
                index = int(re.search(r'\[(\d+)\]',ref['field_path'])[1])
                if index < len(transcript) and (turn_id:=transcript[index].get('turn_id')):
                    text = re.sub(r'(?<!\w)'+re.escape(turn_id)+r'(?!\w)', '',text)
                    text = re.sub(r'\(\s*\)', '',text)
            text = re.sub(r'\s+([,.;:])',r'\1',' '.join(text.split()))
            lines.append('- Acquisition status: ' + text)
            represented_ids.add(fact['fact_id'])
            represented_texts.append(text)
    dates = _unique([str(item['measured_at'])[:10] for item in content.get('objective') or []
                     if re.match(r'^\d{4}-\d{2}-\d{2}', str(item.get('measured_at') or ''))])
    if dates:
        lines.append('- Recorded acquisition dates: ' + ', '.join(dates) + '; exact times remain with the structured readings.')

    safety = content.get('safety_handoff') or {}
    lines += ['', '## Safety and handoff metadata', '', '- Recorded route: ' + str(safety.get('level') or 'not recorded') + '.']
    if 'requires_immediate_action' in safety:
        lines.append('- Immediate action required: ' + str(safety['requires_immediate_action']).lower() + '.')
    rationale = _safety_text(safety.get('rationale') or '', patient)
    if rationale:
        lines.append('- Recorded safety rationale: ' + rationale)

    records = _additional_record_lines(content, display_policy, represented_ids,
        represented_texts + list(content.get('outstanding_questions') or [])
        + [rationale], patient)
    if records:
        lines += ['', '### Relevant existing records (dated and attributed)', '']
        lines += ['- ' + item for item in _unique(records)]

    lines += ['', '### Information to verify', '']
    verification = []
    represented = set()
    represented.update(_safety_text(text, patient) for text in pending_originals)
    for (label, status), texts in pending.items():
        marker = 'Unverified' if status == 'unknown' else status.replace('_', ' ').capitalize()
        verification.append(label + ' — ' + marker + ': ' + _join(texts))
        represented.update(_safety_text(text, patient) for text in texts)
    conflicts += [_clean_statement(f['value'], patient) for f in content.get('facts', [])
                  if f.get('status') == 'disputed' and f['fact_id'] not in superseded
                  and f['fact_id'] not in conflict_ids]
    for text in _unique(conflicts):
        verification.append('Unresolved conflict: ' + text)
        represented.add(_safety_text(text, patient))
    routine_gaps = set(display_policy.get('routine_information_gaps') or [])
    for original in content.get('outstanding_questions') or []:
        if (str(original).strip() in OPERATIONAL_NOTES or original in routine_gaps
                or original in empty_documented_values):
            continue  # Operational notices stay in JSON and the export's audit.
        text = _safety_text(original, patient)
        if text and text != rationale and text not in represented:
            verification.append(text)
    lines += ['- ' + text for text in _verification_lines(verification)] or ['- None recorded in this package.']

    alerts = []
    latest_by_code = OrderedDict()
    for turn in (state.get('interview_data') or {}).get('transcript', []):
        for finding in (turn.get('safety_assessment') or {}).get('findings') or []:
            if finding.get('status') in ('abnormal', 'repeat_required'):
                code = finding.get('code')
                if code:
                    latest_by_code[code] = finding
                else:
                    alerts.append(_safety_text(finding.get('message') or '', patient))
    for code, finding in latest_by_code.items():
        # The authoritative rationale already represents this rule. Keep every
        # original reading/finding in JSON and audit, not repeated in the prose.
        if not re.search(r'(?<!\w)' + re.escape(code) + r'(?!\w)', str(safety.get('rationale') or '')):
            text = _safety_text(finding.get('message') or finding.get('code') or '', patient)
            if text and text != rationale:
                alerts.append(text)
    if alerts:
        lines += ['', '### Recorded measurement flags (not reassessed)', '']
        lines += ['- ' + text for text in _unique(alerts)]
    lines += ['', '- For clinician verification; factual S/O only. Full source, timing and audit data are retained separately.']
    return redact_identity('\n'.join(lines).strip(), patient)


def enrich_physician_package(state, content):
    """Add a display copy while leaving all existing clinical fields intact."""
    profile = patient_profile(state, content)
    content['patient_profile'] = profile
    text = _render_clinical_text(content, state, profile)
    confirmation = state.get('confirmation') or {}
    status = ('confirmed.' if confirmation.get('decision') == 'confirm' and state.get('status') == 'completed'
              else 'not required for escalated handoff.' if state.get('status') == 'escalated' else 'pending.')
    content['physician_summary'] = text + '\n- Patient confirmation: ' + status
    return content


def build_physician_summary_text(content, state=None):
    """Prepare the concise four-section display without changing stored S/O."""
    state = state or {}
    return _render_clinical_text(content, state, patient_profile(state, content))
