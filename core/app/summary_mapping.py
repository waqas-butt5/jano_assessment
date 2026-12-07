"""Map original summary facts to S/O and validate source references and replacements."""
from copy import deepcopy
from decimal import Decimal
import re
from core.interview.summary_presentation import (without_closing_filler, patient_clause_text,
    record_patient_clause_text, is_empty_record_placeholder, is_generic_safety_placeholder)
from .contract import APIError, SPEC
from .engine import new_id

STATUS_MAP = {'reported': 'reported', 'record_supplied': 'documented', 'measured': 'measured',
              'uncertain': 'unknown', 'conflicting': 'disputed', 'denied': 'denied'}

FACT_CATEGORY_ALIASES = {
    'pertinent_positives': 'history_of_present_illness',
    'associated_symptoms': 'history_of_present_illness',
    'relevant_history': 'past_medical_history',
    'medical_history': 'past_medical_history',
    'surgical_history': 'past_medical_history',
    'current_medications': 'medications',
    'allergy': 'allergies',
    'social_history': 'social_exposure_diet',
    'exposure_history': 'social_exposure_diet',
    'reproductive_history': 'ob_history',
}
PATIENT_TOPICS = {
    'chief_complaint': 'Symptoms', 'history_of_present_illness': 'Symptoms',
    'pertinent_negatives': 'Symptoms', 'past_medical_history': 'Medical history',
    'medications': 'Medications', 'allergies': 'Allergies',
    'ob_history': 'Menstrual and pregnancy history',
    'social_exposure_diet': 'Social history', 'family_history': 'Family history',
}


def _patient_topic(fact):
    return ('Patient information' if fact.corrects_profile_field in {'age', 'sex'}
            else PATIENT_TOPICS.get(fact.category, 'Information to check'))


def _patient_thread(fact):
    """Use a model-declared display relationship, never infer one from a heading."""
    key = (fact.patient_merge_key or '').strip().casefold()
    generic = {re.sub(r'[^a-z0-9]', '', label.casefold()) for label in
        list(PATIENT_TOPICS) + list(PATIENT_TOPICS.values()) + [
            'history', 'background', 'known', 'reported', 'clinical_fact', 'all', 'none']}
    return key if key and re.sub(r'[^a-z0-9]', '', key) not in generic else None


# 功能：拒绝无法映射或无法验证事实来源的模型总结，并保留可定位的非病历详情。
def invalid_summary(message, **details):
    raise APIError(503, 'INVALID_SUMMARY_PROVENANCE', message, details)


def _source_anchored_replacement(item, refs, previous, evidence):
    """Resolve a unique correction link after generation, without showing old prose to the model."""
    anchors = item.corrects_source_turn_ids
    if not anchors or not any(ref['kind'] == 'patient_correction' for ref in refs):
        return None
    source_keys = {(ref['kind'], ref['source_id']) for turn in anchors
                   for ref in evidence.get(turn, []) if ref['kind'] != 'patient_correction'}
    if not source_keys or any(turn not in evidence for turn in anchors):
        return None
    superseded = {fact.get('supersedes_fact_id') for fact in previous if fact.get('supersedes_fact_id')}
    candidates = [fact for fact in previous
        if fact['fact_id'] not in superseded and fact['field_path'] == 'subjective.' + item.category
        and any((ref['kind'], ref['source_id']) in source_keys for ref in fact['source_refs'])]
    # Ambiguous targets remain unlinked; never guess using similar wording.
    return candidates[0]['fact_id'] if len(candidates) == 1 else None


# 功能：把原引擎总结转换成协议的主观、客观和事实溯源结构，并验证替代关系。
def map_summary(state, summary):
    subjective = {key: [] for key in SPEC['components']['schemas']['Subjective']['properties']}
    previous = state['summary_history'][-1]['content']['facts'] if state['summary_history'] else []
    facts = deepcopy(previous)
    old_by_id = {fact['fact_id']: fact for fact in previous}
    evidence = state['interview_data']['evidence']
    if not summary.facts:
        invalid_summary('The model summary must contain facts with source references.')
    for fact_index, item in enumerate(summary.facts):
        category = item.category
        if category not in subjective and category != 'objective':
            invalid_summary('A summary fact category does not match the S/O contract.',
                            issue='invalid_category', fact_index=fact_index, category=category)
        refs = []
        for turn_id in item.source_turn_ids:
            if turn_id not in evidence:
                invalid_summary('The model referenced evidence that does not exist.',
                                issue='unknown_source_id', fact_index=fact_index,
                                category=category, source_turn_ids=list(item.source_turn_ids),
                                unknown_source_id=turn_id)
            for ref in evidence[turn_id]:
                if ref not in refs:
                    refs.append(ref)
        if not refs:
            invalid_summary('A model fact has no verifiable source.',
                            issue='missing_verifiable_source', fact_index=fact_index,
                            category=category, source_turn_ids=list(item.source_turn_ids))
        if category != 'objective' and any(ref['kind'] in ('device_measurement', 'manual_measurement') for ref in refs):
            invalid_summary('Objective measurements cannot be classified as subjective patient reports.',
                            issue='measurement_classified_as_subjective', fact_index=fact_index,
                            category=category, source_turn_ids=list(item.source_turn_ids))
        supersedes = item.supersedes_fact_id or _source_anchored_replacement(item, refs, previous, evidence)
        if supersedes:
            old = old_by_id.get(supersedes)
            if (old is None or old['field_path'] != 'subjective.' + category
                    or not any(ref['kind'] == 'patient_correction' for ref in refs)):
                invalid_summary('A replacement must reference a previous fact in the same subjective category and a patient correction.',
                                issue='invalid_replacement', fact_index=fact_index,
                                category=category, source_turn_ids=list(item.source_turn_ids),
                                supersedes_fact_id=supersedes)
        field_path = 'objective' if category == 'objective' else 'subjective.' + category
        fact = dict(fact_id=new_id(), field_path=field_path, value=item.statement,
                    status=STATUS_MAP[item.status.value], source_refs=refs, supersedes_fact_id=supersedes)
        # Reuse IDs for identical facts; retain earlier and superseded facts in the fact history.
        comparable = {key: value for key, value in fact.items() if key != 'fact_id'}
        existing = next((old for old in facts if {key: value for key, value in old.items() if key != 'fact_id'} == comparable), None)
        if existing:
            fact = existing
        else:
            facts.append(fact)
        if category != 'objective':
            subjective[category].append({'text': _visible_text(item.statement), 'fact_ids': [fact['fact_id']]})
    return dict(subjective=subjective, objective=deepcopy(state['measurements']), safety_handoff=state['safety'],
                outstanding_questions=list(dict.fromkeys(summary.unresolved_information + summary.safety_flags
                    + state['interview_data']['safety_flags'])), facts=facts,
                question_answer_audit=state['audit'] if state['context']['consent_recording'] else [])


def _visible_text(text):
    """Hide internal citations in display text, never in stored fact provenance."""
    from core.interview.baseline_interview import BaselineInterviewEngine
    return BaselineInterviewEngine._strip_visible_source_ids(text)


# 功能：将已保存的客观测量格式化为可展示的简洁文本。
def _measurement_summary(state):
    from core.interview.measurement_display import format_measurements
    return format_measurements(state.get('measurements') or [])


def _patient_fact_text(statement):
    """Remove repetitive reporting wrappers, not clinical facts or qualifiers."""
    text = _visible_text(statement).strip().rstrip('.')
    text = re.sub(r'^(?:the )?patient (?:reports|reported|states|stated)\s+(?:that\s+)?', '', text, flags=re.I)
    text = re.sub(r'^(?:the )?patient (?:is|was)\s+', '', text, flags=re.I)
    text = re.sub(r'^(?:the )?patient presents for\s+', 'Visit for ', text, flags=re.I)
    text = re.sub(r'^(?:the )?patient does not know whether\s+', 'Not sure whether ', text, flags=re.I)
    text = re.sub(r'^(?:his|her|their)\s+', '', text, flags=re.I)
    return text  # Preserve case-sensitive units/abbreviations such as mU, MU and pH.


def effective_display_role(fact):
    """Current-problem/medication/allergy gaps are not routine background gaps."""
    if (fact.status.value == 'uncertain' and fact.display_role == 'safety_gap'
            and fact.category in {'past_medical_history', 'medications', 'social_exposure_diet', 'family_history'}):
        # A model's broad safety tag cannot make every ordinary unanswered
        # background item patient-facing. Clinician/JSON retain the gap; an
        # explicitly protected concrete safety statement remains visible.
        return 'important_gap'
    if (fact.status.value == 'uncertain' and fact.display_role == 'routine_gap'
            and fact.category in {'chief_complaint', 'history_of_present_illness',
                                  'pertinent_negatives', 'medications', 'allergies'}):
        return 'important_gap'
    return fact.display_role


def _patient_placeholder_reason(fact, protected=()):
    text = _visible_text(fact.statement)
    if is_generic_safety_placeholder(text):
        return 'generic_safety_notice'
    if (is_empty_record_placeholder(text) and fact.status.value!='conflicting'
            and effective_display_role(fact)!='safety_gap' and fact.statement not in protected):
        return 'empty_record_metadata'
    return None


def _patient_eligible(fact, protected):
    return (fact.category != 'objective' and bool(without_closing_filler(fact.statement))
        and _patient_placeholder_reason(fact,protected) is None
        and not (fact.status.value == 'uncertain'
        and effective_display_role(fact) in {'routine_gap', 'important_gap'}
        and fact.statement not in protected))


def _numbers(text):
    # Decimal formatting may differ, but do not silently lose/add a dose, date,
    # severity or other number. Semantics still come from the same model call.
    return {Decimal(value) for value in re.findall(r'(?<![\w.])-?\d+(?:\.\d+)?', _visible_text(text))}


DISPLAY_CONNECTIVES = set((
    'a an the and or but with without of to from for in on at by as '
    'she he they her his their patient patients it its this that these those '
    'is are was were be been being has have had does do did '
    'report reports reported reporting state states stated note notes noted '
    'deny denies denied describes described remains remain '
).split())


def _display_vocabulary(text):
    """Conservative added-word guard, not an entailment or medical classifier."""
    value = _visible_text(text).lower().replace('’', "'")
    # Equivalent symptom terminology only; never license new anatomy/disease.
    for term,replacement in (
            ('dysuria','pain urination'),('painful','pain'),('urinating','urination'),
            ('urinary','urination'),('palpitations','racing heart')):
        value = re.sub(r'\b'+term+r'\b',replacement,value)
    return set(re.findall(r"[a-z]+(?:'[a-z]+)?",value)) - DISPLAY_CONNECTIVES


def _patient_merge_vocabulary(text):
    """Conservative literal coverage for a fluent join, not semantic entailment.

    Preserve content words/qualifiers and negation. Only expand everyday
    contractions and ignore existing connective/reporting words and pronouns.
    Unfamiliar paraphrases fall back to the unchanged reviewed patient atoms.
    """
    value = _visible_text(text).lower().replace('’', "'")
    for contraction, expanded in (
            ("don't", 'do not'), ("doesn't", 'does not'), ("didn't", 'did not'),
            ("haven't", 'have not'), ("hasn't", 'has not'), ("hadn't", 'had not'),
            ("isn't", 'is not'), ("aren't", 'are not'), ("wasn't", 'was not'),
            ("weren't", 'were not'), ("can't", 'can not'), ('cannot', 'can not'),
            ("couldn't", 'could not'), ("you're", 'you are'), ("you've", 'you have'),
            ("it's", 'it is'), ("there's", 'there is')):
        value = re.sub(r"\b" + re.escape(contraction) + r"\b", expanded, value)
    value = re.sub(r'\bpeeing\b', 'pee', value)
    value = re.sub(r'\bwhenever\b', 'every time', value)
    value = re.sub(r'\b(?:burns|burning)\b', 'burn', value)
    return _display_vocabulary(value) - {'you', 'your', 'yours', 'i', 'my', 'me', 'we', 'our',
        'us', 'which', 'also', 'them', 'him', 'there'}


def _patient_group_words(text, facts, *, canonical_fact=None):
    """Compare onset wording only when two onset views share primary evidence.

    Chief/HPI projections of the SAME P/C onset may use started/began/noticed.
    This does not license dropping a date, uncertainty, negative, descriptor or
    number, or treating distinct symptoms/onsets as equivalent. Raw facts and
    words presented to the patient are never rewritten by this comparison.
    """
    aliases = {'started', 'began', 'noticed', 'since'}
    onset = [f for f in facts if f.history_element == 'onset']
    others = [f for f in facts if f.history_element != 'onset']
    shared = (set.intersection(*(set(f.source_turn_ids) for f in onset)) if len(onset) >= 2 else set())
    shared = {key for key in shared if re.match(r'^[PC]\d+$', key)}
    allowed = (bool(shared) and all(f.category in {'chief_complaint', 'history_of_present_illness'} for f in facts)
        and all(not _patient_merge_vocabulary(f.patient_text or f.statement).intersection(aliases) for f in others))
    if allowed:
        text = re.sub(r'\bfirst noticed\b', 'noticed', text, flags=re.I)
    words = _patient_merge_vocabulary(text)
    if allowed and (canonical_fact is None or canonical_fact.history_element == 'onset') and words & aliases:
        words = (words - aliases - {'then'}) | {'_same_source_onset'}
    return words


def semantic_display_groups(summary, audience, protected=(), *, strict_vocabulary=False):
    """Validate model-declared coverage, not textual similarity. Fail open to raw facts."""
    eligible = {i for i,fact in enumerate(summary.facts)
                if (fact.category != 'objective' and bool(without_closing_filler(fact.statement)) if audience == 'physician'
                    else _patient_eligible(fact, protected))}
    accepted, rejected, covered = [], [], set()
    keys = [fact.display_id for fact in summary.facts]
    by_key = {key:i for i,key in enumerate(keys) if key and keys.count(key) == 1}
    for group_index, group in enumerate(summary.display_groups):
        if group.audience != audience:
            continue
        ids = [by_key.get(key, -1) for key in group.fact_keys]
        reason = None
        if not ids or len(ids) != len(set(ids)) or not set(ids) <= eligible:
            reason = 'invalid_or_ineligible_fact_indices'
        elif set(ids) & covered:
            reason = 'fact_already_displayed'
        else:
            facts = [summary.facts[i] for i in ids]
            categories = {fact.category for fact in facts}
            if (group.category not in categories
                    or (audience == 'physician' and len(categories) != 1)
                    or (audience == 'patient' and len({_patient_topic(fact) for fact in facts}) != 1)):
                reason = 'category_mismatch'
            elif len({fact.status.value for fact in facts}) != 1 and not {
                    fact.status.value for fact in facts} <= {'reported', 'denied'}:
                reason = 'mixed_evidence_statuses'
            elif (audience == 'physician' and any(f.corrects_profile_field for f in facts)
                    and not all(f.corrects_profile_field for f in facts)):
                reason = 'profile_fact_mixed_with_clinical_history'
            elif (audience == 'patient' and strict_vocabulary and len(ids) > 1
                    and _patient_topic(facts[0]) != 'Symptoms'
                    and (None in {_patient_thread(f) for f in facts}
                         or len({_patient_thread(f) for f in facts}) != 1)):
                reason = 'different_patient_threads'
            elif (audience == 'patient' and strict_vocabulary and len(ids) > 1
                    and facts[0].category == 'medications'
                    and len({f.history_element == 'intervention' for f in facts}) > 1):
                reason = 'regular_medicine_mixed_with_current_intervention'
            elif {fact.status.value for fact in facts} == {'uncertain'} and len({effective_display_role(f) for f in facts}) != 1:
                reason = 'mixed_gap_roles'
            else:
                expected = set().union(*(_numbers(f.patient_text or f.statement)
                    if audience=='patient' and strict_vocabulary else _numbers(f.statement)
                    for f in facts))
                if _numbers(group.text) != expected:
                    reason = 'numeric_detail_mismatch'
                elif (strict_vocabulary and audience=='physician' and len(ids)>1
                        and not _display_vocabulary(group.text) <= set().union(
                            *(_display_vocabulary(f.statement) for f in facts))):
                    # Canonical atoms are already professionally phrased.
                    # A newly added content term may be a harmless paraphrase
                    # OR an unsupported qualifier/anatomical inference. Do not
                    # guess: retain the source-linked atomic wording instead.
                    reason = 'new_content_vocabulary'
                elif strict_vocabulary and audience=='physician' and len(ids)>1:
                    actual = _display_vocabulary(group.text)
                    generic = {'not', 'no', 'none', 'known', 'current', 'currently', 'unknown',
                        'uncertain', 'unsure', 'takes', 'take', 'taken', 'use', 'used', 'uses', 'any'}
                    missing_atom = any((_display_vocabulary(f.statement) - generic)
                        and not (_display_vocabulary(f.statement) - generic).intersection(actual) for f in facts)
                    quoted_drugs = set().union(*(_display_vocabulary(name)
                        for f in facts if f.category=='medications'
                        for _, name in re.findall(r'''(?<!\w)(["'])([^"';\n]{1,60})\1(?!\w)''', f.statement)))
                    protected_clinical_items = (facts[0].category in {'medications', 'pertinent_negatives'}
                        and all(f.status.value in {'reported', 'denied'} for f in facts)
                        and actual != set().union(*(_display_vocabulary(f.statement) for f in facts)))
                    if missing_atom or not quoted_drugs <= actual or protected_clinical_items:
                        reason = 'physician_fact_content_coverage_mismatch'
                if reason is None and (strict_vocabulary and audience=='patient' and len(ids)>1
                        and _patient_group_words(group.text, facts) != set().union(
                            *(_patient_group_words(f.patient_text or _patient_fact_text(f.statement), facts,
                                                 canonical_fact=f) for f in facts))):
                    # A group cannot claim to cover a quoted list while losing
                    # its named items, qualifiers or negations. This deliberately
                    # conservative check can reject an equivalent paraphrase.
                    reason = 'patient_content_coverage_mismatch'
                elif reason is None and not _visible_text(group.text).strip():
                    reason = 'empty_display_text'
                elif reason is None and re.search(r'(?i)\b(?:source_turn_ids|fact_indices|supersedes_fact_id|patient_merge_key)\b', group.text):
                    reason = 'internal_field_in_display'
                elif reason is None and audience=='patient' and (is_generic_safety_placeholder(group.text)
                                              or is_empty_record_placeholder(group.text)):
                    reason = 'generic_patient_placeholder'
        if reason:
            detail = dict(group_index=group_index, reason=reason,
                          fact_keys=group.fact_keys, fact_indices=ids)
            if reason == 'patient_content_coverage_mismatch':
                expected_words = set().union(*(_patient_group_words(
                    f.patient_text or _patient_fact_text(f.statement), facts, canonical_fact=f) for f in facts))
                actual_words = _patient_group_words(group.text, facts)
                detail.update(missing_content_words=sorted(expected_words-actual_words),
                              added_content_words=sorted(actual_words-expected_words))
            rejected.append(detail)
        else:
            if len(ids) == 1:
                # No semantic merge is needed for a singleton. Reuse the
                # original wording so a display rewrite cannot add detail.
                fact = summary.facts[ids[0]]
                text = fact.statement if audience == 'physician' else fact.patient_text
                if audience=='patient' and text and (is_generic_safety_placeholder(text)
                                                     or is_empty_record_placeholder(text)):
                    text = _patient_fact_text(fact.statement)
                if text:
                    group = group.model_copy(update={'text':_visible_text(text).strip()})
            accepted.append(group)
            covered.update(ids)
    return accepted, dict(accepted_group_count=len(accepted), rejected_groups=rejected,
        represented_fact_indices=sorted(covered), fallback_fact_indices=sorted(eligible-covered),
        verification='Declared fact coverage, categories, evidence status and numeric details; not a semantic entailment proof.')


def _group_indices(summary, group):
    # Only called for groups whose local keys have already been validated.
    by_key = {fact.display_id:i for i,fact in enumerate(summary.facts)}
    return [by_key[key] for key in group.fact_keys]


def _patient_topic_entries(facts, protected=(), atomic=False):
    grouped, seen = {}, set()
    for fact in facts:
        if not _patient_eligible(fact,protected):
            continue
        # The existing summary call can provide concise, patient-friendly
        # wording. Never force clinical prose back into the visible patient text.
        text = (_visible_text(fact.patient_text).strip().rstrip('.') if fact.patient_text
                else _patient_fact_text(fact.statement))
        if is_generic_safety_placeholder(text) or is_empty_record_placeholder(text):
            # An incorrectly empty patient paraphrase cannot erase a concrete
            # underlying fact, especially an actual safety item.
            text = _patient_fact_text(fact.statement)
        status = fact.status.value
        text = record_patient_clause_text(text) if status=='record_supplied' else patient_clause_text(text)
        if status=='record_supplied' and not text:
            text = record_patient_clause_text(_patient_fact_text(fact.statement))
        # Display annotations never delete facts or hide a reported/denied
        # statement. Older unannotated summaries remain conservative.
        if (status == 'uncertain' and effective_display_role(fact) in {'routine_gap', 'important_gap'}
                and fact.statement not in protected):
            continue
        key = (_patient_topic(fact), status == 'record_supplied')
        # Do not collapse different modalities (uncertain vs reported) or old
        # records into current reports merely because their text is identical.
        identity = (key, status, text)
        if not text or identity in seen:
            continue
        seen.add(identity)
        if status == 'uncertain':
            text = 'Unclear: ' + text
        elif status == 'conflicting':
            text = 'Conflicting reports: ' + text
        grouped.setdefault(key, []).append(text)
    points = []
    # Split long topics BETWEEN complete facts; never cut facts or impose a
    # global bullet limit. Every retained unique fact is represented.
    topic_order = {topic: index for index, topic in enumerate(dict.fromkeys(PATIENT_TOPICS.values()))}
    for (topic, from_record), statements in sorted(grouped.items(), key=lambda item: (topic_order.get(item[0][0], -1), item[0][1])):
        label = 'Your existing record notes: ' if from_record else ''
        if atomic:
            points.extend((topic, label + text + '.') for text in statements)
            continue
        chunk = []
        for text in statements:
            if chunk and len((' '.join(chunk) + ' ' + text).split()) > 65:
                points.append((topic, label + '. '.join(chunk) + '.'))
                chunk = []
            chunk.append(text)
        if chunk:
            points.append((topic, label + '. '.join(chunk) + '.'))
    return points


def apply_patient_display(state, summary):
    """Project patient text from verified facts; leave all facts/statuses intact."""
    protected = set(summary.safety_flags + (state.get('interview_data') or {}).get('safety_flags', []))
    reviewed = ((state.get('interview_data') or {}).get('summary_fact_review') or {}).get('status') == 'verified'
    groups, audit = semantic_display_groups(summary, 'patient', protected,
                                           strict_vocabulary=reviewed)
    points, ranked_points = [], []
    for group in groups:
        status = summary.facts[_group_indices(summary, group)[0]].status.value
        prefix = ('Unclear: ' if status == 'uncertain' else 'Conflicting reports: ' if status == 'conflicting'
                  else 'Your existing record notes: ' if status == 'record_supplied' else '')
        text = _visible_text(group.text).strip()
        if status=='record_supplied':
            text = record_patient_clause_text(text)
            if not text:
                text = record_patient_clause_text(' '.join(_patient_fact_text(summary.facts[i].statement)
                    for i in _group_indices(summary,group)))
        if not text:
            continue
        points.append((_patient_topic(summary.facts[_group_indices(summary, group)[0]]),prefix + text))
        ranked_points.append((min(_group_indices(summary, group)), points[-1]))
    # Missing, invalid or older ungrouped outputs retain every eligible fact.
    # Never discard an uncovered atom merely because a display is shorter.
    if reviewed:
        for i in audit['fallback_fact_indices']:
            ranked_points.extend((i, point) for point in
                _patient_topic_entries([summary.facts[i]], protected, atomic=True))
        points = [point for _, point in sorted(ranked_points, key=lambda item: item[0])]
    else:
        points += _patient_topic_entries([summary.facts[i] for i in audit['fallback_fact_indices']], protected)
    measurements = _measurement_summary(state)
    if measurements:
        points.append(('Measurements', 'Your recorded measurements were: ' + measurements + '.'))
    # Keep operational safety state for clinician handoff/JSON. Patient
    # confirmation needs specific source-supported items, not a blanket notice.
    # A visit with only routine gaps must still offer an honest confirmation
    # screen, not invent symptoms or reinterpret a missing answer as negative.
    from .physician_summary import redact_identity
    from .patient_messages import patient_point_text
    patient = (state.get('context') or {}).get('patient') or {}
    grouped = {}
    for topic, point in points:
        text = without_closing_filler(patient_point_text(redact_identity(point, patient))).strip()
        if text and text not in grouped.setdefault(topic, []):
            grouped[topic].append(text if text.endswith(('.', '?', '!')) else text + '.')
    from core.interview.summary_presentation import PATIENT_TOPIC_ORDER
    topic_order = PATIENT_TOPIC_ORDER
    summary.patient_summary_points = [topic + ': ' + text
        for topic in topic_order for text in grouped.get(topic, [])] or [
        'No symptom or history details have been established yet.']


def summary_display_policy(state, summary, content):
    """Save display choices internally, not as changes to the clinical API facts."""
    protected = set(summary.safety_flags + (state.get('interview_data') or {}).get('safety_flags', []))
    patient_protected = set(protected)
    protected.update(item.statement for item in summary.facts
                     if item.status.value == 'conflicting'
                     or effective_display_role(item) in {'important_gap', 'safety_gap'})
    omitted = []
    for item in summary.facts:
        if (item.status.value != 'uncertain' or effective_display_role(item) != 'routine_gap'
                or item.statement in protected):
            continue
        for fact in content.get('facts', []):
            if (fact.get('field_path') == 'subjective.' + item.category
                    and fact.get('value') == item.statement and fact.get('status') == 'unknown'):
                omitted.append(fact['fact_id'])
    routine = [text for text in summary.routine_information_gaps
               if text in summary.unresolved_information and text not in protected]
    overrides = [dict(fact_index=i, category=item.category, supplied_role=item.display_role,
                      effective_role=effective_display_role(item), reason='material_domain_gap')
                 for i,item in enumerate(summary.facts) if item.display_role != effective_display_role(item)]
    reviewed = ((state.get('interview_data') or {}).get('summary_fact_review') or {}).get('status') == 'verified'
    _, patient_audit = semantic_display_groups(summary, 'patient', patient_protected,
                                              strict_vocabulary=reviewed)
    if reviewed:
        patient_audit['mode'] = 'reviewed_semantic_groups_with_atomic_fallback'
    physician_groups, physician_audit = semantic_display_groups(summary, 'physician', protected,
        strict_vocabulary=((state.get('interview_data') or {}).get('summary_fact_review') or {}).get('status')=='verified')
    mapped = []
    for group in physician_groups:
        ids = []
        for i in _group_indices(summary, group):
            item = summary.facts[i]
            ids += [f['fact_id'] for f in content.get('facts', [])
                if f.get('field_path') == 'subjective.' + item.category
                and f.get('value') == item.statement and f.get('status') == STATUS_MAP[item.status.value]]
        mapped.append(dict(category=group.category, text=_visible_text(group.text), fact_ids=list(dict.fromkeys(ids))))
    from .summary_profile import profile_corrections
    corrections, correction_rejections = profile_corrections(state, summary)
    review = (state.get('interview_data') or {}).get('summary_fact_review') or {}
    profile_only = set(review.get('profile_only_fact_keys') or []) if review.get('status')=='verified' else set()
    profile_only_ids = []
    for correction in corrections:
        item = summary.facts[correction['fact_index']]
        correction['fact_ids'] = [fact['fact_id'] for fact in content.get('facts', [])
            if fact.get('field_path') == 'subjective.' + item.category
            and fact.get('value') == item.statement and fact.get('status') == STATUS_MAP[item.status.value]]
        if item.display_id in profile_only:
            profile_only_ids.extend(correction['fact_ids'])
    placeholder_omissions = []
    for item in summary.facts:
        reason = _patient_placeholder_reason(item,patient_protected)
        if reason:
            ids = [fact['fact_id'] for fact in content.get('facts', [])
                   if fact.get('field_path') == ('objective' if item.category=='objective' else 'subjective.'+item.category)
                   and fact.get('value')==item.statement and fact.get('status')==STATUS_MAP[item.status.value]]
            placeholder_omissions.append(dict(fact_ids=ids,reason=reason))
    # Keep the current selection separate from retained historical fact revisions.
    current_ids = []
    for item in summary.facts:
        refs = []
        for turn_id in item.source_turn_ids:
            for ref in (state.get('interview_data') or {}).get('evidence', {}).get(turn_id, []):
                if ref not in refs:
                    refs.append(ref)
        current_ids += [fact['fact_id'] for fact in content.get('facts', [])
            if fact.get('field_path') == ('objective' if item.category=='objective' else 'subjective.'+item.category)
            and fact.get('value') == item.statement and fact.get('status') == STATUS_MAP[item.status.value]
            and fact.get('source_refs') == refs]
    def current_fact_ids(item):
        return [f['fact_id'] for f in content.get('facts', [])
            if f.get('field_path') == 'subjective.' + item.category
            and f.get('value') == item.statement and f.get('status') == STATUS_MAP[item.status.value]
            and f['fact_id'] in current_ids]
    chief = next((f for f in summary.facts if f.category == 'chief_complaint'
                  and f.status.value == 'reported' and current_fact_ids(f)), None)
    orientation = (dict(text=chief.statement, fact_ids=current_fact_ids(chief))
                   if chief and chief.history_element == 'onset' else None)
    onset_ids = [fid for f in summary.facts if f.category == 'history_of_present_illness'
        and f.history_element == 'onset' and f.status.value == 'reported' for fid in current_fact_ids(f)]
    return dict(version='audience_summary_v5_separate_physician_categories', routine_gap_fact_ids=list(dict.fromkeys(omitted)),
                physician_hpi_orientation=orientation, physician_hpi_onset_fact_ids=onset_ids,
                current_summary_fact_ids=list(dict.fromkeys(current_ids)),
                physician_records_policy='selected_current_facts_not_already_displayed',
                routine_information_gaps=list(dict.fromkeys(routine)), role_overrides=overrides,
                semantic_grouping=dict(patient=patient_audit, physician=physician_audit),
                physician_display_groups=mapped, profile_corrections=corrections,
                profile_only_fact_ids=list(dict.fromkeys(profile_only_ids)),
                patient_placeholder_omissions=placeholder_omissions,
                patient_safety_display='specific_source_supported_items_only',
                rejected_profile_corrections=correction_rejections,
                patient_display_mode='reviewed_groups_with_atomic_fallback' if reviewed else 'semantic_groups')


# 功能：用修复后仍可验证的事实重建展示文本，避免被剔除的无来源声明继续出现。
def _rebuild_visible_summary(state, summary):
    from core.interview.baseline_interview import PhysicianSummarySection

    subjective_facts = [item for item in summary.facts if item.category != 'objective']
    measurements = _measurement_summary(state)

    heading_by_category = {
        'chief_complaint': 'Subjective - Chief concern',
        'history_of_present_illness': 'Subjective - History of present illness',
        'pertinent_negatives': 'Subjective - Pertinent negatives',
        'past_medical_history': 'Subjective - Relevant history',
        'medications': 'Subjective - Medications',
        'allergies': 'Subjective - Allergies',
        'ob_history': 'Subjective - Reproductive/OB history',
        'social_exposure_diet': 'Subjective - Social/exposure history',
        'family_history': 'Subjective - Family history',
        'objective': 'Objective',
    }
    grouped = {}
    for item in summary.facts:
        grouped.setdefault(heading_by_category[item.category], []).append(_visible_text(item.statement.strip()))
    if measurements:
        grouped['Objective'] = [measurements]

    original_context = next((section.points for section in summary.physician_summary_sections
                             if section.heading == 'Consultation context'), None)
    sections = []
    if original_context:
        sections.append(PhysicianSummarySection(heading='Consultation context', points=original_context))
    order = [
        'Subjective - Chief concern', 'Subjective - History of present illness',
        'Subjective - Pertinent negatives', 'Subjective - Relevant history',
        'Subjective - Medications', 'Subjective - Allergies',
        'Subjective - Reproductive/OB history', 'Subjective - Social/exposure history',
        'Subjective - Family history', 'Objective',
    ]
    for heading in order:
        if grouped.get(heading):
            sections.append(PhysicianSummarySection(heading=heading, points=grouped[heading]))
    safety_points = list(dict.fromkeys(summary.safety_flags + summary.unresolved_information))
    sections.append(PhysicianSummarySection(
        heading='Safety and handoff',
        points=safety_points or ['No additional safety statement was generated.'],
    ))

    chief = next((item.statement for item in subjective_facts
                  if item.category == 'chief_complaint'), None)
    chief = chief or next((item.statement for item in subjective_facts
                          if item.category == 'history_of_present_illness'), None)
    apply_patient_display(state, summary)
    summary.chief_concern = _visible_text(chief) if chief else 'Not established in the verified facts.'
    summary.concise_narrative = (' '.join(_visible_text(item.statement.strip()) for item in subjective_facts
        if item.category == 'history_of_present_illness') or summary.chief_concern)
    summary.physician_summary_sections = sections
    return summary


# 功能：对映射失败的事实做最小修复；无法验证的单条事实被剔除而不拖垮整份总结。
def repair_summary_mapping(state, summary):
    repaired = summary.model_copy(deep=True)
    evidence = state['interview_data']['evidence']
    previous = state['summary_history'][-1]['content']['facts'] if state['summary_history'] else []
    old_by_id = {fact['fact_id']: fact for fact in previous}
    allowed = set(SPEC['components']['schemas']['Subjective']['properties']) | {'objective'}
    kept = []
    repairs = []
    for fact_index, item in enumerate(repaired.facts):
        original_category = item.category
        item.category = FACT_CATEGORY_ALIASES.get(item.category, item.category)
        if item.category != original_category:
            repairs.append({'fact_index': fact_index, 'action': 'category_alias_repaired',
                            'from': original_category, 'to': item.category})
        if item.category not in allowed:
            repairs.append({'fact_index': fact_index, 'action': 'fact_removed',
                            'reason': 'invalid_category', 'category': item.category,
                            'valid_source_turn_ids': [],
                            'invalid_source_turn_ids': list(item.source_turn_ids)})
            continue
        valid_source_ids = [turn_id for turn_id in item.source_turn_ids if turn_id in evidence]
        invalid_source_ids = [turn_id for turn_id in item.source_turn_ids
                              if turn_id not in evidence]
        if valid_source_ids != item.source_turn_ids:
            repairs.append({'fact_index': fact_index, 'action': 'unknown_source_ids_removed',
                            'category': item.category,
                            'removed_source_ids': invalid_source_ids})
            item.source_turn_ids = valid_source_ids
        refs = [ref for turn_id in item.source_turn_ids for ref in evidence[turn_id]]
        if not refs:
            repairs.append({'fact_index': fact_index, 'action': 'fact_removed',
                            'reason': 'missing_verifiable_source', 'category': item.category,
                            'valid_source_turn_ids': valid_source_ids,
                            'invalid_source_turn_ids': invalid_source_ids})
            continue
        if item.category != 'objective' and any(ref['kind'] in ('device_measurement', 'manual_measurement')
                                                for ref in refs):
            repairs.append({'fact_index': fact_index, 'action': 'measurement_category_repaired',
                            'from': item.category, 'to': 'objective'})
            item.category = 'objective'
        if item.supersedes_fact_id:
            old = old_by_id.get(item.supersedes_fact_id)
            valid_replacement = (old is not None
                and old['field_path'] == 'subjective.' + item.category
                and any(ref['kind'] == 'patient_correction' for ref in refs))
            if not valid_replacement:
                # Only an EXACT restatement with the same category and status
                # can safely lose a redundant replacement link. This repairs
                # metadata, not truth: changed/unsupported claims still fail.
                same = (old is not None and old['field_path'] == 'subjective.' + item.category
                        and ' '.join(_visible_text(old['value']).split()) == ' '.join(_visible_text(item.statement).split())
                        and old['status'] == STATUS_MAP[item.status.value])
                if same:
                    repairs.append({'fact_index': fact_index, 'action': 'unchanged_fact_replacement_link_removed',
                                    'supersedes_fact_id': item.supersedes_fact_id})
                    item.supersedes_fact_id = None
                    kept.append(item)
                    continue
                repairs.append({'fact_index': fact_index, 'action': 'fact_removed',
                                'reason': 'invalid_replacement', 'category': item.category,
                                'valid_source_turn_ids': valid_source_ids,
                                'invalid_source_turn_ids': invalid_source_ids})
                continue
        kept.append(item)
    repaired.facts = kept
    # Stable local keys do not change when another fact is removed. A group
    # touching any removed fact is discarded, not silently retargeted.
    kept_keys = {item.display_id for item in kept if item.display_id}
    groups = []
    for index, group in enumerate(repaired.display_groups):
        if set(group.fact_keys) <= kept_keys:
            groups.append(group)
        else:
            repairs.append(dict(action='display_group_removed', group_index=index,
                                reason='references_removed_fact'))
    repaired.display_groups = groups
    if not kept:
        return None, repairs
    rebuilt = _rebuild_visible_summary(state, repaired)
    return rebuilt, repairs
