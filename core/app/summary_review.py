"""Bounded, primary-evidence review of summary atoms and their audience projections."""
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError

from core.interview.baseline_interview import BaselineFactStatus, BaselineSummaryFact, SummaryDisplayGroup
from core.interview.llm import load_prompt
from .observability import TRACE
from .telemetry import record_model_retry, record_fallback
from .summary_profile import known_profile_report


class SourceClause(BaseModel):
    quote: str = Field(min_length=1)
    disposition: Literal['represented', 'non_clinical', 'superseded']
    fact_keys: list[str]
    category: str | None = Field(default=None, description=(
        'Classify the quoted clinical unit by its own meaning before linking facts. '
        'For represented clauses use one allowed_fact_category matching the linked '
        'facts. Brief chief-complaint labels may cite the same symptom unit as HPI, '
        'but other domains must be split even in one answer. '
        'Use null for non_clinical or superseded clauses.'))
    information_state: Literal['known', 'uncertain', 'refused', 'conflicting'] | None = Field(
        default=None, description=(
            'For a represented clause, classify its evidence independently: known '
            'includes explicit denials and qualified substantive reports; uncertain '
            'or refused means an unanswered clinical detail, not a negative. Null otherwise.'))
    profile_field: Literal['age', 'sex', 'pregnancy_status'] | None = Field(
        default=None, description=(
            'Only the registration field explicitly expressed by this source unit. '
            'Separate any additional clinical history from a profile-only unit. '
            'Menstrual dates/changes, test results and requests are NOT pregnancy_status.'))


class TurnReview(BaseModel):
    turn_id: str
    clauses: list[SourceClause] = Field(min_length=1)


class DraftFactReview(BaseModel):
    draft_key: str
    outcome: Literal['retained', 'corrected', 'split', 'duplicate', 'unsupported', 'non_clinical',
        'superseded', 'stored_measurement', 'profile_metadata']
    final_fact_keys: list[str]
    reason: str


class ProfileReview(BaseModel):
    field: Literal['age', 'sex', 'pregnancy_status']
    outcome: Literal['unchanged', 'corrected', 'uncertain']
    value: Literal['F','M','other','not_provided','pregnant','not_pregnant',
                   'not_applicable','prefer_not_to_say','pregnant_no','pregnant_yes'] | Annotated[
                       str,Field(pattern=r'^\d+$')] | None = Field(
        description='Age as a digit string; otherwise use the exact canonical sex/pregnancy enum. Null for unchanged/uncertain. Do not invent enum spellings.')
    fact_keys: list[str]


class RemainingGap(BaseModel):
    text: str
    fact_keys: list[str] = Field(min_length=1, description=(
        'Every gap must link a source-supported canonical fact. Create a sourced '
        'uncertain fact first or return no gap. Never add unsourced handoff prose.'))


CATEGORY_DEFINITIONS = {
    'chief_complaint': 'Brief principal current symptom or consultation request; not background history.',
    'history_of_present_illness': 'Current symptom course, positive associations, modifiers and impact; current physiological ability/function, including oral-fluid tolerance.',
    'pertinent_negatives': 'ONLY explicitly denied associated CURRENT symptoms. NOT a bucket for all negative statements.',
    'past_medical_history': 'Past/current conditions, previous episodes, surgery/procedures/hospitalizations, including their explicit denials.',
    'medications': 'Medicine use or non-use, dose, adherence, purpose and drug response, including negative medication history.',
    'allergies': 'Substance/reaction and qualified or explicit absence of known allergies.',
    'social_exposure_diet': 'Habitual or voluntary diet/fluid intake, habits, activity, social circumstances and exposures, including denials. NOT physiological tolerance/ability during the current illness; that belongs in HPI.',
    'family_history': 'Family conditions or their explicit absence/uncertainty.',
    'ob_history': 'Menstrual, obstetric, pregnancy, reproductive history and related clinical requests, including negatives.',
    'objective': 'Authoritative returned measurements or documented clinical findings; not inferred from patient speech.',
}


class SummaryEvidenceReview(BaseModel):
    facts: list[BaselineSummaryFact] = Field(min_length=1)
    turn_reviews: list[TurnReview] = Field(min_length=1, description='Complete source-clause review for every required patient turn, including unchanged turns during repair.')
    draft_fact_reviews: list[DraftFactReview]
    profile_reviews: list[ProfileReview] = Field(min_length=3, max_length=3, description='Complete age, sex and pregnancy_status reconciliation, also during repair.')
    display_groups: list[SummaryDisplayGroup]
    remaining_gaps: list[RemainingGap]
    safety_flags: list[str]


class SummaryDisplayRepair(BaseModel):
    display_groups: list[SummaryDisplayGroup]


class SummaryEvidencePatch(BaseModel):
    """Only changed source-review entries; the application preserves the rest."""
    facts: list[BaselineSummaryFact] = Field(default_factory=list)
    remove_fact_keys: list[str] = Field(default_factory=list)
    turn_reviews: list[TurnReview] = Field(default_factory=list)
    profile_reviews: list[ProfileReview] = Field(default_factory=list)
    draft_fact_reviews: list[DraftFactReview] = Field(default_factory=list)


def _apply_evidence_patch(review, patch):
    result = review.model_copy(deep=True)
    changed = {f.display_id for f in patch.facts} | set(patch.remove_fact_keys)
    if len({f.display_id for f in patch.facts}) != len(patch.facts):
        raise ValueError('Duplicate patched fact keys.')
    replacements = {f.display_id: f for f in patch.facts}
    result.facts = [replacements.pop(f.display_id, f) for f in result.facts
                    if f.display_id not in patch.remove_fact_keys] + list(replacements.values())
    for field, key in [('turn_reviews', 'turn_id'), ('profile_reviews', 'field'),
                       ('draft_fact_reviews', 'draft_key')]:
        updates = getattr(patch, field)
        keyed = {getattr(item, key): item for item in updates}
        current = getattr(result, field)
        if len(keyed) != len(updates) or not set(keyed) <= {getattr(item, key) for item in current}:
            raise ValueError('Patch references duplicate or unknown review entries.')
        setattr(result, field, [keyed.get(getattr(item, key), item) for item in current])
    result.display_groups = [g for g in result.display_groups if not changed.intersection(g.fact_keys)]
    return result


def _normalize(text):
    return ' '.join(text.lower().replace('’', "'").replace('‘', "'").split())


def _literal_pregnancy_belief_projection(review, turns):
    """Project an explicit qualified belief, not a pregnancy value or causal story.

    Only a literal standalone 'I don't think I'm pregnant' unit (optionally
    preceded by 'I take them so') is handled. Other predicates, explanations,
    tests, dates and mixed reproductive history are left for source review.
    Medicine context must already have its own sourced fact. Original wording
    and all removed display assertions stay in the normalization audit.
    """
    notes = []
    source = {t['turn_id']: _normalize(t.get('text') or '') for t in turns}
    belief = re.compile(r"\bi (?:don't|do not) think (?:i'm|i am) pregnant\b", re.I)
    preamble = re.compile(r"^[-—–,:;\s]*(?:(?:i take (?:them|it)\s+)?so\s*)?$", re.I)
    for fact in review.facts:
        if (fact.category != 'ob_history' or re.search(
                r'\b(?:mother|father|daughter|son|sister|brother|wife|husband|partner|guardian|caregiver)\b',
                fact.statement, re.I)):
            continue
        units = [(turn, clause) for turn in review.turn_reviews for clause in turn.clauses
            if clause.disposition == 'represented' and fact.display_id in clause.fact_keys]
        if not units:
            continue
        matched = []
        for turn, clause in units:
            literal = _normalize(clause.quote)
            match = belief.search(literal)
            medicines = [f for f in review.facts if f.category == 'medications'
                         and turn.turn_id in f.source_turn_ids]
            if (not match or clause.fact_keys != [fact.display_id]
                    or clause.category != 'ob_history' or not medicines
                    or turn.turn_id not in fact.source_turn_ids
                    or literal not in source.get(turn.turn_id, '')
                    or not preamble.fullmatch(literal[:match.start()])
                    or literal[match.end():].strip(' .!?;,:—–-')):
                break
            matched.append((turn, clause, match, medicines[0]))
        else:
            if not any(re.search(r'\b(?:because|so|why|reason|pills?|birth control|contracept\w*|prevent\w*)\b',
                                 text or '', re.I) for text in (fact.statement, fact.patient_text)):
                continue
            old = dict(statement=fact.statement, patient_text=fact.patient_text)
            fact.statement = 'Does not think they are pregnant.'
            fact.patient_text = "You don't think you're pregnant."
            for turn, clause, match, medication in matched:
                # Keep exact original spelling/punctuation in source quotes.
                original_match = belief.search(clause.quote.replace('’', "'").replace('‘', "'"))
                if not original_match:
                    continue
                prefix = clause.quote[:original_match.start()]
                if prefix.strip(' .!?;,:—–-').lower() not in {'', 'so'}:
                    turn.clauses.append(SourceClause(quote=prefix, disposition='represented',
                        fact_keys=[medication.display_id], category='medications',
                        information_state='known', profile_field=None))
                # A linking 'so' belongs to this original belief clause; keep
                # it quoted even though display prose omits the causal bridge.
                if prefix.strip(' .!?;,:—–-').lower() != 'so':
                    clause.quote = clause.quote[original_match.start():]
            notes.append(dict(kind='literal_qualified_belief_display_projection',
                fact_key=fact.display_id, original=old,
                value=dict(statement=fact.statement, patient_text=fact.patient_text),
                source_turn_ids=list(fact.source_turn_ids),
                reason='Verbatim qualified belief retained; no causal explanation or pregnancy value inferred. Raw source text and medication fact retained.'))
    return notes


def normalize_review(review, draft, evidence, context, *, turns=(), authoritative_safety_flags=()):
    """Repair representation only; never infer a clinical value from prose."""
    from .summary_mapping import FACT_CATEGORY_ALIASES
    from .contract import SPEC
    result = review.model_copy(deep=True)
    notes = []
    allowed = set(SPEC['components']['schemas']['Subjective']['properties']) | {'objective'}
    draft_by_key = {f['display_id']:f for f in draft}
    parents = {}
    for mapping in result.draft_fact_reviews:
        original = draft_by_key.get(mapping.draft_key)
        if original:
            for key in mapping.final_fact_keys:
                parents.setdefault(key,set()).add(original['category'])
    for fact in result.facts:
        refs = [ref for turn in fact.source_turn_ids for ref in evidence.get(turn,[])]
        complete_refs = bool(fact.source_turn_ids) and all(evidence.get(turn) for turn in fact.source_turn_ids)
        if complete_refs and fact.status.value in {'reported','denied','record_supplied','measured'}:
            source_status = (BaselineFactStatus.RECORD_SUPPLIED if refs and all(ref.get('kind')=='record' for ref in refs)
                else BaselineFactStatus.MEASURED if refs and all(ref.get('kind') in {'device_measurement','manual_measurement'} for ref in refs)
                else None)
            if source_status and source_status != fact.status:
                notes.append(dict(kind='evidence_status_normalized',fact_key=fact.display_id,
                                  original=fact.status.value,value=source_status.value))
                fact.status = source_status
        original = fact.category
        fact.category = FACT_CATEGORY_ALIASES.get(fact.category,fact.category)
        prior = parents.get(fact.display_id,set())
        if fact.category not in allowed and len(prior)==1 and prior <= allowed:
            fact.category = next(iter(prior))
        if fact.category != original:
            notes.append(dict(kind='category_normalized',fact_key=fact.display_id,original=original,value=fact.category))
        if (fact.status.value=='denied' and fact.category in {'chief_complaint','history_of_present_illness'}
                and fact.history_element=='associated_symptoms'):
            notes.append(dict(kind='symptom_denial_classified',fact_key=fact.display_id,
                              original=fact.category,value='pertinent_negatives'))
            fact.category='pertinent_negatives'
        if fact.status.value=='uncertain' and fact.display_role=='clinical_fact':
            # Canonical uncertain atoms represent missing/uncertain answers,
            # not confirmed patient facts. Keep them for handoff. Explicit
            # safety_gap tags/flags and all conflicting facts stay visible.
            fact.display_role='important_gap'
            notes.append(dict(kind='uncertain_display_role_normalized',fact_key=fact.display_id,
                              original='clinical_fact',value='important_gap'))
    turn_text = {turn['turn_id']:_normalize(turn.get('text') or '') for turn in turns}
    for turn in result.turn_reviews:
        for clause in turn.clauses:
            source = turn_text.get(turn.turn_id,'')
            quote = _normalize(clause.quote)
            if source and quote not in source:
                # Repair only an added opening connective when the entire
                # remainder is an unambiguous verbatim source substring.
                literal = re.sub(r'^(?:and|but)\s+', '',clause.quote,flags=re.I)
                if literal != clause.quote and source.count(_normalize(literal)) == 1:
                    notes.append(dict(kind='quote_connective_repaired',turn_id=turn.turn_id,
                                      original=clause.quote,value=literal))
                    clause.quote = literal
                    quote = _normalize(literal)
            if (source and quote in source and clause.disposition=='represented'
                    and clause.information_state=='uncertain'
                    and re.match(r"^i can (?!(?:only\s+)?(?:guess\b|tell\b|say\b|imagine\b|assume\b|recall\b|remember\b|be sure\b|be certain\b))",quote)
                    and any(f.display_id in clause.fact_keys and f.status.value=='reported'
                            for f in result.facts)):
                # A directly asserted ability with an uncertainty qualifier
                # is partly known, not a pure unanswered detail. Fact wording
                # and its qualifiers still require independent source review.
                notes.append(dict(kind='qualified_ability_source_state_normalized',
                    turn_id=turn.turn_id,quote=clause.quote,original='uncertain',value='known'))
                clause.information_state='known'
            original = clause.category
            clause.category = FACT_CATEGORY_ALIASES.get(original, original)
            if clause.category != original:
                notes.append(dict(kind='clause_category_normalized',turn_id=turn.turn_id,
                                  original=original,value=clause.category))
    by_key = {fact.display_id:fact for fact in result.facts}
    for turn in result.turn_reviews:
        expanded = []
        for clause in turn.clauses:
            literal = _normalize(clause.quote).strip(' .!?')
            generic_unknown = re.fullmatch(
                r"(?:sorry[,;]?\s*)?i(?:\s+(?:don't|do not)(?:\s+really)?\s+know|"
                r"(?:'m|\s+am)\s+(?:not\s+(?:really\s+)?(?:sure|certain)|unsure))"
                r"(?:\s+about\s+(?:that|this|it))?(?:[,;]\s*sorry)?",literal)
            if (generic_unknown and clause.disposition=='represented'
                    and clause.information_state=='uncertain' and clause.fact_keys
                    and all(key in by_key and by_key[key].status.value=='uncertain' for key in clause.fact_keys)
                    and literal in turn_text.get(turn.turn_id,'')):
                domains = {}
                for key in clause.fact_keys:
                    domains.setdefault(by_key[key].category,[]).append(key)
                if len(domains)>1 or clause.category not in domains:
                    expanded += [clause.model_copy(update=dict(category=category,fact_keys=keys))
                                 for category,keys in domains.items()]
                    notes.append(dict(kind='generic_unknown_domains_projected',turn_id=turn.turn_id,
                        original_category=clause.category,domains=domains,quote=clause.quote))
                    continue
            expanded.append(clause)
        turn.clauses = expanded
        source = turn_text.get(turn.turn_id,'')
        covered = set()
        for clause in turn.clauses:
            quote = _normalize(clause.quote)
            if quote:
                for match in re.finditer(re.escape(quote),source):
                    covered.update(range(match.start(),match.end()))
        for match in re.finditer(r'\b(?:and|but)\b',source):
            if any(index not in covered for index in range(match.start(),match.end())):
                turn.clauses.append(SourceClause(quote=match[0],disposition='non_clinical',
                    fact_keys=[],category=None,information_state=None,profile_field=None))
                notes.append(dict(kind='connective_quote_coverage_restored',
                    turn_id=turn.turn_id,quote=match[0]))
    for profile in result.profile_reviews:
        if profile.value is None:
            continue
        original = profile.value
        value = original.strip().lower().replace(' ','_')
        for prefix in ('patient_reports_','patient_reported_','reported_'):
            value = value.removeprefix(prefix)
        for suffix in ('_patient_reported','_reported'):
            value = value.removesuffix(suffix)
        if profile.field=='sex':
            value = {'female':'F','woman':'F','male':'M','man':'M','f':'F','m':'M'}.get(value,value)
        elif profile.field=='pregnancy_status':
            # Equivalent value spellings only; clinical support is still
            # checked against actual patient evidence below.
            value = {'pregnant_no':'not_pregnant','pregnant_yes':'pregnant'}.get(value,value)
        profile.value = value
        if value != original:
            notes.append(dict(kind='profile_enum_normalized',field=profile.field,original=original,value=value))
    for mapping in result.draft_fact_reviews:
        original = draft_by_key.get(mapping.draft_key)
        if not original or mapping.final_fact_keys or mapping.outcome not in {'retained','duplicate'}:
            continue
        refs = [ref for turn in original['source_turn_ids'] for ref in evidence.get(turn,[])]
        replacement = None
        if original['category']=='objective' and refs and all(ref.get('kind') in {'device_measurement','manual_measurement'} for ref in refs):
            replacement = 'stored_measurement'
        elif original['status']=='record_supplied' and (not original['source_turn_ids'] or (refs and all(
                ref.get('kind')=='record' and ref.get('record_table')=='patients' for ref in refs))) and context.get('patient'):
            replacement = 'profile_metadata'
        if replacement:
            notes.append(dict(kind='metadata_mapping_normalized',draft_key=mapping.draft_key,original=mapping.outcome,value=replacement))
            mapping.outcome = replacement
    notes += _literal_pregnancy_belief_projection(result, turns)
    from .summary_mapping import _patient_merge_vocabulary, _numbers
    by_key = {f.display_id: f for f in result.facts}
    for turn in result.turn_reviews:
        if turn.turn_id not in evidence:
            continue
        for clause in turn.clauses:
            if (clause.disposition != 'represented' or clause.information_state != 'known'
                    or _normalize(clause.quote) not in turn_text.get(turn.turn_id, '')):
                continue
            words = _patient_merge_vocabulary(clause.quote)
            negatives = {'not', 'no', 'never', 'without'}
            if not words - negatives:
                continue
            for key in clause.fact_keys:
                fact = by_key.get(key)
                if (not fact or turn.turn_id in fact.source_turn_ids or not fact.source_turn_ids
                        or not fact.patient_text or fact.category != clause.category
                        or fact.status.value not in {'reported', 'denied'}):
                    continue
                target = _patient_merge_vocabulary(fact.patient_text)
                if (words <= target and bool(words & negatives) == bool(target & negatives)
                        and _numbers(clause.quote) <= _numbers(fact.patient_text)):
                    fact.source_turn_ids.append(turn.turn_id)
                    notes.append(dict(kind='corroborating_source_citation_restored', fact_key=key,
                        turn_id=turn.turn_id, quote=clause.quote,
                        reason='Exact quoted subclaim matches existing patient wording, category, quantities and polarity; claim unchanged.'))
    for fact in result.facts:
        refs = [ref for turn in fact.source_turn_ids for ref in evidence.get(turn, [])]
        literal = ' '.join(_normalize(clause.quote) for turn in result.turn_reviews
            for clause in turn.clauses if fact.display_id in clause.fact_keys
            and clause.disposition == 'represented'
            and _normalize(clause.quote) in turn_text.get(turn.turn_id, ''))
        if (refs and all(ref.get('kind') in {'patient_message', 'patient_correction'} for ref in refs)
                and re.search(r'\blast year\b', literal)
                and not re.search(r'\b(?:one|a|1) year ago\b', literal)):
            before = dict(statement=fact.statement, patient_text=fact.patient_text)
            for field in ('statement', 'patient_text'):
                value = getattr(fact, field)
                if value:
                    setattr(fact, field, re.sub(
                        r'\b(?:(?:about|approximately|roughly)\s+)?(?:one|a|1)\s+year ago\b',
                        'last year', value, flags=re.I))
            if before != dict(statement=fact.statement, patient_text=fact.patient_text):
                notes.append(dict(kind='literal_calendar_reference_restored', fact_key=fact.display_id,
                    original=before, value=dict(statement=fact.statement, patient_text=fact.patient_text),
                    source_turn_ids=list(fact.source_turn_ids)))
    # Do not provide an untraced prose channel for new clinical conclusions.
    # Actual safety routing/state is authoritative and remains untouched.
    allowed_flags = {fact.statement for fact in result.facts} | set(authoritative_safety_flags)
    kept_flags = []
    for flag in result.safety_flags:
        if flag in allowed_flags:
            if flag not in kept_flags:
                kept_flags.append(flag)
        else:
            notes.append(dict(kind='untraced_summary_safety_flag_excluded',
                original=flag,reason='Not an exact sourced fact statement or authoritative safety flag; retained in audit only.'))
    result.safety_flags = kept_flags
    return result, notes


def validate_review(review, turns, draft, evidence, context):
    """Check source/coverage structure, not proof of clinical semantic entailment."""
    errors = []
    keys = [fact.display_id for fact in review.facts]
    if any(not key for key in keys) or len(keys) != len(set(keys)):
        return ['Final facts need unique nonempty display_id values.']
    by_key = dict(zip(keys, review.facts))
    from .contract import SPEC
    categories = set(SPEC['components']['schemas']['Subjective']['properties']) | {'objective'}
    expected = {turn['turn_id']: turn for turn in turns}
    ids = [item.turn_id for item in review.turn_reviews]
    if len(ids) != len(set(ids)) or set(ids) != set(expected):
        errors.append('turn_reviews must contain each required patient turn exactly once: ' + ', '.join(expected))
    represented = set()
    source_units = {}
    source_signatures = {}
    for item in review.turn_reviews:
        if item.turn_id not in expected:
            continue
        source = _normalize(expected[item.turn_id].get('text') or '')
        covered = set()
        for clause in item.clauses:
            quote = _normalize(clause.quote)
            starts = [m.start() for m in re.finditer(re.escape(quote), source)] if quote else []
            if not starts:
                errors.append(item.turn_id + ': quote is not present in the actual patient answer.')
                continue
            for start in starts:
                covered.update(range(start, start + len(quote)))
            refs = set(clause.fact_keys)
            if not refs <= set(by_key):
                errors.append(item.turn_id + ': clause references a missing fact key.')
                continue
            if clause.disposition == 'represented':
                negative_belief = re.search(r"\bi (?:don't|do not) (?:think|believe)\b", quote)
                if negative_belief:
                    prefix = quote[:negative_belief.start()].strip(' ,;:—–-')
                    if re.search(r'\b(?:and|but)\s*$', prefix) and re.sub(
                            r'^(?:and|but|so)\s*$', '', prefix):
                        errors.append(item.turn_id + ': split the quoted source unit before its '
                            'negative-belief qualification. Link the earlier explicit report and '
                            'the later qualified belief separately; do not make an unrelated '
                            'explicit denial uncertain or drop the later qualification.')
                if not refs or any(item.turn_id not in by_key[key].source_turn_ids for key in refs):
                    missing = [key for key in sorted(refs) if item.turn_id not in by_key[key].source_turn_ids]
                    errors.append(item.turn_id + ': represented clauses must link facts citing this turn. '
                        'Affected fact keys: ' + ', '.join(missing) + '; exact quote: ' + clause.quote
                        + ' Add the corroborating turn to these facts only if this quote supports '
                        'the linked claim; otherwise link the correct fact. Do not regenerate unrelated facts.')
                if clause.category not in categories:
                    errors.append(item.turn_id + ': each represented source clause needs one allowed category; '
                                  'classify the source unit before linking facts.')
                elif any(by_key[key].category != clause.category
                        and {by_key[key].category,clause.category} !=
                            {'chief_complaint','history_of_present_illness'} for key in refs):
                    errors.append(item.turn_id + ': source clause category ' + clause.category
                                  + ' does not match linked facts ' + ', '.join(sorted(refs))
                                  + '. Split mixed-domain facts and quote/link the corresponding source units; '
                                  'do not relabel an unrelated clause to match the fact or omit any detail.')
                if clause.information_state is None:
                    errors.append(item.turn_id + ': classify represented source information_state independently.')
                for key in refs:
                    if (by_key[key].category == 'medications' and re.search(
                            r"\b(?:think|believe|suspect)\b[^.!?;]*\bpregnant\b",
                            clause.quote, re.I)):
                        errors.append(item.turn_id + ': separate the stated pregnancy-status belief '
                            'from medicine use/purpose into ob_history, preserving its qualification. '
                            'A qualified belief is not a confirmed status or registration correction.')
                    source_units.setdefault(key, []).append(clause)
                    source_signatures.setdefault(key, []).append(
                        (item.turn_id, _normalize(clause.quote), clause.profile_field))
                represented.update(refs)
            elif clause.disposition == 'non_clinical' and refs:
                errors.append(item.turn_id + ': non-clinical clauses must not create clinical facts.')
            elif clause.disposition == 'superseded' and (not refs or not any(
                    item.turn_id in by_key[key].corrects_source_turn_ids for key in refs)):
                errors.append(item.turn_id + ': superseded clauses need a source-anchored replacement.')
        if any(char.isalnum() and i not in covered for i, char in enumerate(source)):
            errors.append(item.turn_id + ': quoted clause review omitted words from the original answer.')
    for fact in review.facts:
        if fact.category not in categories:
            errors.append(str(fact.display_id) + ': invalid clinical category.')
        if not fact.source_turn_ids or any(turn not in evidence for turn in fact.source_turn_ids):
            errors.append(str(fact.display_id) + ': invalid source references.')
        refs = [ref for turn in fact.source_turn_ids for ref in evidence.get(turn,[])]
        if fact.category != 'objective' and any(ref.get('kind') in {'device_measurement','manual_measurement'} for ref in refs):
            errors.append(str(fact.display_id) + ': a device reading is not a subjective report.')
        if fact.category == 'objective' and refs and all(ref.get('kind') in {'patient_message','patient_correction'} for ref in refs):
            errors.append(str(fact.display_id) + ': patient speech does not establish an objective measurement.')
        if any(turn in expected for turn in fact.source_turn_ids) and fact.display_id not in represented:
            errors.append(str(fact.display_id) + ': patient-supported fact lacks a represented source clause.')
        hidden_gap = (fact.status.value=='uncertain'
                      and fact.display_role in {'routine_gap','important_gap'}
                      and fact.statement not in review.safety_flags)
        if fact.category != 'objective' and not fact.patient_text and not hidden_gap:
            errors.append(str(fact.display_id) + ': patient_text is required for each reviewed clinical atom.')
        units = source_units.get(fact.display_id, [])
        raw_patient = ' '.join(expected[turn].get('text') or ''
                               for turn in fact.source_turn_ids if turn in expected)
        source_scope = ' '.join(unit.quote for unit in units)
        if (fact.category == 'pertinent_negatives' and fact.status.value in {'reported', 'denied'}
                and refs and all(ref.get('kind') in {'patient_message', 'patient_correction'} for ref in refs)
                and not any(re.match(r'^(?:no|none|not at all)(?:[.!?,]|$)', _normalize(unit.quote)) for unit in units)):
            for color in ('black', 'red', 'blue', 'green', 'yellow', 'brown', 'white'):
                if (any(re.search(r'\b'+color+r'\b', text or '', re.I)
                        for text in (fact.statement, fact.patient_text))
                        and not re.search(r'\b'+color+r'\b', source_scope, re.I)):
                    errors.append(str(fact.display_id) + ': named negative appearance "' + color
                        + '" was not supplied in the quoted patient answer. A denial of one '
                        'finding does not deny another option in the question; keep only the '
                        'actual denial and retain unresolved items as unknown when relevant.')
        if (fact.category == 'medications' and refs
                and all(ref.get('kind') in {'patient_message', 'patient_correction'} for ref in refs)
                and re.search(r'\b(?:how often|frequency)\b', source_scope, re.I)
                and not re.search(r'\b(?:dose|dosage|strength|how much|how many|mg|mcg|milligrams?)\b', source_scope, re.I)
                and any(re.search(r'\b(?:dose|dosage|strength)\b', text or '', re.I)
                        for text in (fact.statement, fact.patient_text))):
            errors.append(str(fact.display_id) + ': a source about uncertain medicine frequency '
                'does not establish unrecalled dose/strength. Retain the actual frequency '
                'qualification only; do not add an unasked dose-memory claim.')
        if fact.status.value in {'reported', 'denied'} and units:
            # Reject a clear lexical strengthening for model repair; never
            # manufacture a corrected clinical claim or change safety routing.
            qualified = any(re.match(r"^(?:(?:and|but|so)[, ]*)?i\s+(?:do not|don't)\s+"
                                     r"(?:think|believe)\b", _normalize(unit.quote).lstrip(' ,;:—–-'))
                            for unit in units)
            qualifier = r"\b(?:think|believe|thinks|believes|uncertain|unsure|not sure|unclear|unconfirmed)\b"
            if qualified and any(text and not re.search(qualifier, text, re.I)
                                 for text in [fact.statement, fact.patient_text]):
                errors.append(str(fact.display_id) + ': preserve the source negative-belief '
                    'qualification in BOTH canonical statement and patient_text; do not turn '
                    'a qualified belief into a confirmed denial. Split unrelated source clauses.')
            comparison = r"\b(?:worse|worsening|improved|improving|better|improvement)\b"
            if (fact.category == 'history_of_present_illness'
                    and any(re.search(comparison, text or '', re.I)
                            for text in [fact.statement, fact.patient_text])
                    and not re.search(comparison, source_scope, re.I)):
                errors.append(str(fact.display_id) + ': symptom trend/comparison lacks explicit '
                    'patient evidence. Earlier and current symptoms alone do not establish '
                    'improvement or worsening. Preserve the observed times and severity instead.')
        # Conservative added-content guards on explicit uncertainty, not a
        # semantic classifier. Ambiguous synonyms are repaired against source,
        # never silently accepted or rewritten into a clinical conclusion.
        uncertain_proposition = re.compile(r"(?:don't know|do not know|not sure|unsure|uncertain|cannot say|can't say)\s+(?:if|whether)\b",re.I)
        if (refs and all(ref.get('kind') in {'patient_message','patient_correction'} for ref in refs)
                and any(uncertain_proposition.search(unit.quote) for unit in units)
                and (fact.status.value=='uncertain' or re.search(
                    r"\b(?:unknown|uncertain|unsure|unclear|undetermined|not know|don't know|do not know)\b",fact.statement,re.I))):
            from .summary_mapping import _display_vocabulary
            allowed = _display_vocabulary(raw_patient) | set((
                'i you me my your there anyone someone people knows know known knowing '
                'unsure uncertain uncertainty unclear unknown undetermined whether if '
                'same other others some detail details status cannot say specify also who whom whose which '
                'recall remember confirm determine identify not problem condition').split())
            vocabulary = _display_vocabulary(raw_patient)
            if 'available' in vocabulary:
                allowed.add('availability')
            if 'pregnant' in vocabulary:
                allowed.add('pregnancy')
            if vocabulary.intersection({'urine', 'pee', 'peed', 'urination'}):
                # Equivalent urinary-output wording, not new clinical content.
                allowed.update('passing passed void voided voiding output volume urination'.split())
            if re.search(r'\b(?:less|more|same|usual|normal|than)\b', raw_patient, re.I):
                allowed.update({'compared', 'comparison'})
            if re.search(r'\b(?:ate|eat|eaten|drank|drink|drunk|consumed)\b',raw_patient,re.I):
                allowed.update('food meal shared exposure consumed'.split())
            added = _display_vocabulary(fact.statement) - allowed
            if added:
                errors.append(str(fact.display_id) + ': explicit unknown proposition adds content not present in patient evidence: '
                    + ', '.join(sorted(added)) + '. Preserve the exact actor, action and object of uncertainty. '
                    'Use source wording for an ambiguous synonym; do not invent a consequence or broaden the unknown.')
        if (fact.status.value in {'reported','denied'} and raw_patient and refs
                and all(ref.get('kind') in {'patient_message','patient_correction'} for ref in refs)
                and re.search(r'\b(?:beforehand|before|prior to|afterwards|after|following|preceded)\b',fact.statement,re.I)
                and not re.search(r'\b(?:beforehand|before|afterwards|after|following|later|then|subsequently|prior|previous|earlier|last|ago)\b',raw_patient,re.I)):
            errors.append(str(fact.display_id) + ': relative timing/order was added without an explicit source sequence. '
                          'Preserve the reported dates/times instead of assuming exposure preceded onset.')
        if (fact.category=='history_of_present_illness' and fact.status.value in {'reported','denied'}
                and re.search(r'(?:^|[.;,]|\band\b|\bbut\b)\s*(?:(?:(?:the patient|patient|he|she|they|you)\s+)?(?:reports?\s+)?(?:no|denies)\s+'
                    r'(?!(?:change|improvement|worsening|progression|relief|benefit|response|clear|specific|known)\b)'
                    r'|(?:the patient|patient|he|she|they|you)\s+(?:(?:is|are|was|were)\s+not\s+'
                    r'(?!(?:sure|certain|clear|able|confident|aware|willing|comfortable)\b)))',
                    fact.statement,re.I)):
            errors.append(str(fact.display_id) + ': split the standalone symptom denial from HPI into pertinent_negatives. '
                          'Keep positive course, modifiers and function in HPI; quote and classify each source unit separately.')
        if (units and all(unit.information_state in {'uncertain','refused'} for unit in units)
                and fact.status.value != 'uncertain'):
            errors.append(str(fact.display_id) + ': only unknown/refused source units support this fact. '
                          'Use status=uncertain and a gap display_role, not reported/denied; '
                          'keep a partly known medicine or symptom only when known source units also support it.')
        if (fact.status.value=='uncertain' and units
                and all(unit.information_state in {'uncertain','refused'} for unit in units)
                and re.search(
                    r"(?:^|[.;:,]|\b(?:and|but))\s*(?:the )?(?:patient|she|he|they|you)\s+"
                    r"(?:(?:does not know|is unsure)\s+(?:and|but)\s+)?"
                    r"(?:cannot|can't|couldn't|could not|(?:is |was )?unable to|(?:is |was )?not able to|will|plans? to|intends? to|agrees? to)\s+"
                    r"(?!know\b|recall\b|remember\b|say\b|specify\b|confirm\b|tell\b|identify\b|determine\b|describe\b|be sure\b)",
                    fact.statement, re.I)):
            errors.append(str(fact.display_id) + ': an unknown/refused-only answer does not support '
                          'an extra ability, access, future action or agreement claim. State only the '
                          'unknown/refused clinical detail. If the patient explicitly reported an action '
                          'or limitation, quote it as a separate known source unit and fact.')
        if (fact.display_role in {'routine_gap','important_gap','safety_gap'}
                and fact.status.value not in {'uncertain','conflicting'}):
            errors.append(str(fact.display_id) + ': a pure gap display_role conflicts with a known fact status. '
                          'Split known and unknown information or use clinical_fact for a substantive qualified report.')
        if fact.patient_text and re.match(r"(?i)^(?:i\b|i'm\b|my\b|we\b|our\b)", fact.patient_text.strip()):
            errors.append(str(fact.display_id) + ': rewrite patient_text in patient-directed language, not first-person speech.')
        if fact.patient_text and len(fact.patient_text.split()) > 60:
            errors.append(str(fact.display_id) + ': split this long clinical unit into shorter atoms without omitting information.')
    # Typed medication/allergy/family/social records are separate domains.
    # Do not infer domains from disease keywords or unrestricted document prose.
    typed_domains = {'medications':'medications','allergies':'allergies',
                     'family_history':'family_history','social_history':'social_exposure_diet'}
    for row in context.get('api_record_evidence') or []:
        source_id = row.get('turn_id')
        ref_domains = {typed_domains[ref.get('record_table')] for ref in evidence.get(source_id,[])
                       if ref.get('record_table') in typed_domains}
        if not ref_domains:
            heading = re.match(r'^(medication_history(?:_\w+)?|medications?|allergies|family_history|social_history(?:_\w+)?):',
                               (row.get('record') or {}).get('extracted_text') or '',re.I)
            if heading:
                label=heading[1].lower()
                ref_domains = {'medications' if label.startswith('medication') else
                    'social_exposure_diet' if label.startswith('social_history') else label}
        if len(ref_domains)!=1:
            continue
        domain=next(iter(ref_domains))
        for fact in review.facts:
            if source_id in fact.source_turn_ids and fact.category!=domain:
                errors.append(str(fact.display_id)+': typed '+domain+' record is mixed into '+fact.category
                    +'. Split different domains into separately sourced facts; retain the original supported detail, '
                    'do not change the source label or move an entire mixed fact into one domain.')
    # Preserve a supplied strength for a selected prescription, without
    # extracting unrelated numbers from multi-topic clinical documents.
    dose_pattern = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)\s*(mcg|micrograms?|µg|mg|milligrams?|mL|ml|IU)\b')
    def dose_values(text):
        aliases = {'microgram':'mcg','micrograms':'mcg','µg':'mcg',
                   'milligram':'mg','milligrams':'mg','ml':'mL'}
        return {(Decimal(n),aliases.get(unit,unit)) for n,unit in dose_pattern.findall(text)}
    for row in context.get('api_record_evidence') or []:
        source_id = row.get('turn_id')
        record = row.get('record') or {}
        selected = [fact for fact in review.facts if source_id in fact.source_turn_ids
                    and fact.category=='medications' and fact.status.value in
                    {'reported','denied','record_supplied','measured'}]
        if not selected:
            continue
        text = record.get('dose')
        if not isinstance(text,str):
            excerpt = record.get('extracted_text') or ''
            text = excerpt if ('\n' not in excerpt and re.match(
                r'^(?:medication_history|medications?|prescription)\s*:',excerpt,re.I)) else ''
        required = dose_values(text)
        if len(required)==1 and not required <= dose_values(' '.join(f.statement for f in selected)):
            errors.append(', '.join(str(f.display_id) for f in selected)
                + ': selected prescription omits or changes its documented strength/unit. '
                + 'Retain the supplied regimen separately from unknown actual use: ' + text)
    profile_units = {}
    for fact in review.facts:
        units = source_units.get(fact.display_id, [])
        fields = {unit.profile_field for unit in units}
        if units and None not in fields and len(fields)==1 and fact.status.value in {'reported','denied'}:
            signature = (next(iter(fields)),fact.status.value,
                         tuple(sorted(set(source_signatures[fact.display_id]))))
            if signature in profile_units:
                errors.append(str(fact.display_id) + ': duplicate profile-only fact for the same quoted '
                              'registration unit as ' + profile_units[signature]
                              + '. Return one canonical fact and use that same key for profile reconciliation '
                              'and patient display; retain all sources, not a second paraphrase.')
            else:
                profile_units[signature] = fact.display_id
    draft_ids = [item.draft_key for item in review.draft_fact_reviews]
    if len(draft_ids) != len(set(draft_ids)) or set(draft_ids) != {item['display_id'] for item in draft}:
        errors.append('draft_fact_reviews must account for every draft fact exactly once.')
    for item in review.draft_fact_reviews:
        if not set(item.final_fact_keys) <= set(by_key) or (item.outcome in {'retained','corrected','split','duplicate'} and not item.final_fact_keys):
            errors.append(item.draft_key + ': invalid final fact mapping.')
        original = next((f for f in draft if f['display_id']==item.draft_key),None)
        if original:
            refs = [ref for turn in original['source_turn_ids'] for ref in evidence.get(turn,[])]
            if item.outcome=='stored_measurement' and (original['category']!='objective' or not refs
                    or not all(ref.get('kind') in {'device_measurement','manual_measurement'} for ref in refs)):
                errors.append(item.draft_key + ': stored_measurement requires authoritative device/manual sources.')
            if item.outcome=='profile_metadata' and not (
                    (refs and all(ref.get('kind')=='record' and ref.get('record_table')=='patients' for ref in refs))
                    or (not original['source_turn_ids'] and original['status']=='record_supplied' and context.get('patient'))):
                errors.append(item.draft_key + ': profile_metadata requires actual registration sources.')
    fields = [item.field for item in review.profile_reviews]
    if len(fields) != len(set(fields)) or set(fields) != {'age','sex','pregnancy_status'}:
        errors.append('profile_reviews must explicitly reconcile age, sex and pregnancy_status.')
    for item in review.profile_reviews:
        if not set(item.fact_keys) <= set(by_key):
            errors.append(item.field + ': profile review references an invalid fact.')
        elif item.outcome == 'corrected':
            linked = [by_key[key] for key in item.fact_keys]
            valid_value = (bool(re.fullmatch(r'\d+', item.value or '')) if item.field == 'age'
                else item.value in ({'F','M','other','not_provided'} if item.field == 'sex'
                else {'pregnant','not_pregnant','not_applicable','prefer_not_to_say'}))
            if not valid_value or not linked or not any(known_profile_report(f,item.field,item.value) and any(
                    ref.get('kind') in {'patient_message','patient_correction'}
                    for turn in f.source_turn_ids for ref in evidence.get(turn, [])) for f in linked):
                errors.append(item.field + ': correction needs a valid value and actual patient evidence.')
            if len(linked) != 1 or any(not source_units.get(f.display_id)
                    or any(unit.profile_field != item.field for unit in source_units[f.display_id])
                    for f in linked):
                errors.append(item.field + ': use one profile-only fact linked only to source clauses for this field. '
                              'Split menstrual changes, dates, test results, requests and other history '
                              'into separate facts; they must not disappear into the profile.')
        elif item.outcome == 'unchanged' and item.value is not None:
            old = (context.get('patient') or context).get(item.field)
            if str(old) != item.value:
                errors.append(item.field + ': unchanged value differs from registration.')
    corrected_keys = [key for item in review.profile_reviews if item.outcome=='corrected' for key in item.fact_keys]
    if len(corrected_keys) != len(set(corrected_keys)):
        errors.append('Separate corrected profile fields into independent facts.')
    for item in review.remaining_gaps:
        if not set(item.fact_keys) <= set(by_key):
            errors.append('remaining_gaps references an invalid fact key.')
    return errors


def _partitions(summary):
    """Plan legal clinician groups before asking for prose, not after rejection."""
    from .summary_mapping import effective_display_role, _display_vocabulary
    groups = {}
    for fact in summary.facts:
        if fact.category == 'objective':
            continue
        category = fact.category
        status = 'known' if fact.status.value in {'reported','denied'} else fact.status.value
        role = ('profile' if fact.corrects_profile_field else
                effective_display_role(fact) if status == 'uncertain' else 'clinical_fact')
        groups.setdefault((category,status,role), []).append(fact)
    return [dict(category=(next((f.category for f in facts if f.category=='history_of_present_illness'), facts[0].category)),
                 status=status, role=role, fact_keys=[f.display_id for f in facts],
                 allowed_content_vocabulary=sorted(set().union(*(_display_vocabulary(f.statement) for f in facts))))
            for (_,status,role), facts in groups.items()]


def review_summary(model, session, state, output):
    """One review plus at most two repairs; failed review preserves the original draft."""
    from .summary_mapping import (semantic_display_groups, _rebuild_visible_summary,
        _patient_eligible, _patient_topic, _patient_merge_vocabulary, _patient_thread)
    summary = output.clinician_summary
    draft = [dict(f.model_dump(mode='json'), display_id='D'+str(i+1)) for i,f in enumerate(summary.facts)]
    turns = [turn for turn in session.transcript if turn.get('speaker')=='patient'
             and turn.get('turn_id') and (turn.get('text') or '').strip()]
    prompt = (load_prompt('summary_evidence_review.txt') + '\n\n'
              + load_prompt('physician_hpi_opening.txt'))
    payload = dict(mode='summary_evidence_review', patient_context=deepcopy(session.patient_context),
        transcript=deepcopy(session.transcript), draft_facts=draft,
        draft_remaining_gaps=summary.unresolved_information,
        required_patient_turn_ids=[turn['turn_id'] for turn in turns],
        required_profile_fields=['age','sex','pregnancy_status'])
    from .contract import SPEC
    payload['allowed_fact_categories'] = sorted(set(SPEC['components']['schemas']['Subjective']['properties']) | {'objective'})
    payload['category_definitions'] = CATEGORY_DEFINITIONS
    payload['patient_context'].pop('previous_api_facts', None)
    audit = dict(status='pending', draft_facts=draft, attempts=[], prompt=prompt,
        category_policy='source_clause_categories_v2_information_and_profile',
        prompt_sha256=sha256(prompt.encode()).hexdigest(),
        verification='Source quotes, turn/fact coverage and profile reconciliation are checked structurally; clinical semantic review remains necessary.')
    previous_audit = state['interview_data'].get('summary_fact_review')
    if previous_audit:
        state['interview_data'].setdefault('summary_fact_review_history',[]).append(previous_audit)
    state['interview_data']['summary_fact_review'] = audit
    token = TRACE.set({**(TRACE.get() or {}), 'model_purpose':'summary_evidence_review'})
    try:
        review = None
        for attempt in range(3):
            if attempt:
                record_model_retry()
            candidate = None
            normalizations = []
            try:
                candidate = model.llm.generate_structured(system_prompt=prompt,
                    user_prompt=json.dumps(payload,ensure_ascii=False), response_model=SummaryEvidenceReview)
                candidate, normalizations = normalize_review(candidate,draft,
                    state['interview_data']['evidence'],session.patient_context,turns=turns,
                    authoritative_safety_flags=list(state['interview_data'].get('safety_flags') or [])
                        + [value for value in [(state.get('safety') or {}).get('rationale')] if value])
                errors = validate_review(candidate, turns, draft,
                    state['interview_data']['evidence'], session.patient_context)
            except ValidationError as exc:
                errors = ['.'.join(str(part) for part in item['loc']) + ': ' + item['msg']
                          for item in exc.errors(include_input=False,include_url=False)]
            except Exception as exc:
                errors = ['Review call failed: ' + type(exc).__name__]
            audit['attempts'].append(dict(errors=errors,
                normalizations=normalizations,
                rejected_review=candidate.model_dump(mode='json') if errors and isinstance(candidate,SummaryEvidenceReview) else None))
            if not errors:
                review = candidate
                break
            payload['repair_errors'] = errors
            if isinstance(candidate,SummaryEvidenceReview):
                payload['review_to_repair'] = candidate.model_dump(mode='json')
                payload['repair_instruction'] = (
                    'Repair this candidate against the original primary evidence and repair_errors. '
                    'Return the COMPLETE response including unchanged facts, every required turn review '
                    'and all three profile reviews, never a patch or changed entries only. '
                    'Preserve correctly extracted facts and source coverage. Fix only invalid '
                    'links, category/state/profile splits or missing content; do not regenerate '
                    'unrelated facts or make source labels agree by erasing their meaning.')
        for patch_attempt in range(2):
            if review is not None or not isinstance(candidate, SummaryEvidenceReview):
                break
            # A small source/link defect must not force re-extraction of the
            # whole history. Make at most two targeted patches, then run ALL the
            # original coverage/provenance checks again before accepting it.
            record_model_retry()
            patch = None
            normalizations = []
            try:
                patch = model.llm.generate_structured(system_prompt=load_prompt('summary_source_patch.txt'),
                    user_prompt=json.dumps(dict(mode='summary_source_patch',
                        repair_errors=errors, review_to_repair=candidate.model_dump(mode='json'),
                        transcript=session.transcript, patient_context=payload['patient_context'],
                        allowed_fact_categories=payload['allowed_fact_categories']), ensure_ascii=False),
                    response_model=SummaryEvidencePatch)
                if not isinstance(patch, SummaryEvidencePatch):
                    raise ValueError('Wrong patch response type.')
                candidate = _apply_evidence_patch(candidate, patch)
                candidate, normalizations = normalize_review(candidate, draft,
                    state['interview_data']['evidence'], session.patient_context, turns=turns,
                    authoritative_safety_flags=list(state['interview_data'].get('safety_flags') or [])
                        + [value for value in [(state.get('safety') or {}).get('rationale')] if value])
                errors = validate_review(candidate, turns, draft,
                    state['interview_data']['evidence'], session.patient_context)
                if not errors:
                    review = candidate
            except Exception as exc:
                errors = ['Targeted source patch failed: ' + type(exc).__name__]
            audit['attempts'].append(dict(mode='targeted_source_patch', patch_attempt=patch_attempt + 1, errors=errors,
                normalizations=normalizations,
                patch=patch.model_dump(mode='json') if isinstance(patch, SummaryEvidencePatch) else None,
                rejected_review=candidate.model_dump(mode='json') if errors else None))
        if review is None:
            audit['status'] = 'unverified'
            record_fallback('summary_evidence_review','preserve_draft','SUMMARY_REVIEW_UNVERIFIED')
            result = output.model_copy(deep=True)
            result.review_required = True
            result.generation_warnings = list(dict.fromkeys(result.generation_warnings + [
                'Summary completeness could not be verified; clinician review is required.']))
            return result
        refined = summary.model_copy(deep=True)
        refined.facts = review.facts
        # Apply the explicit reconciliation result, not optional per-fact tags.
        for fact in refined.facts:
            fact.corrects_profile_field = None
            fact.corrected_profile_value = None
        by_key = {fact.display_id:fact for fact in refined.facts}
        for profile in review.profile_reviews:
            if profile.outcome == 'corrected':
                fact = next(f for key in profile.fact_keys if known_profile_report(f:=by_key[key],profile.field,profile.value))
                fact.corrects_profile_field = profile.field
                fact.corrected_profile_value = profile.value
        refined.display_groups = review.display_groups
        refined.unresolved_information = list(dict.fromkeys(gap.text for gap in review.remaining_gaps if not gap.fact_keys))
        refined.routine_information_gaps = []
        refined.safety_flags = list(dict.fromkeys(review.safety_flags))
        _, grouping = semantic_display_groups(refined,'physician',strict_vocabulary=True)
        from .summary_mapping import _display_vocabulary
        repeated_meaning = False
        stops = {'not', 'no', 'think', 'thinks', 'known', 'current', 'currently', 'any', 'noticed'}
        known = [f for f in refined.facts if f.status.value in {'reported', 'denied'}]
        for i, left in enumerate(known):
            for right in known[i+1:]:
                if left.category != right.category or left.status != right.status:
                    continue
                a = _display_vocabulary(left.statement) - stops
                b = _display_vocabulary(right.statement) - stops
                if min(len(a), len(b)) >= 2 and len(a & b) / min(len(a), len(b)) >= 0.9:
                    repeated_meaning = True
        if grouping['rejected_groups'] or grouping['fallback_fact_indices'] or repeated_meaning:
            audit['display_repair_attempted'] = True
            record_model_retry()
            token2 = TRACE.set({**(TRACE.get() or {}), 'model_purpose':'summary_display_repair'})
            try:
                repaired = model.llm.generate_structured(system_prompt=(
                        load_prompt('physician_summary_merge.txt') + '\n\n'
                        + load_prompt('physician_hpi_opening.txt')),
                    user_prompt=json.dumps(dict(mode='physician_display_repair',
                        facts=[f.model_dump(mode='json') for f in refined.facts],
                        required_partitions=_partitions(refined)),ensure_ascii=False),
                    response_model=SummaryDisplayRepair)
                refined.display_groups = ([g for g in refined.display_groups if g.audience=='patient']
                    + [g for g in repaired.display_groups if g.audience=='physician'])
            except Exception as exc:
                audit['display_repair_error'] = type(exc).__name__
            finally:
                TRACE.reset(token2)
        _, grouping = semantic_display_groups(refined,'physician',strict_vocabulary=True)
        audit.update(status='verified', turn_reviews=[r.model_dump() for r in review.turn_reviews],
            draft_fact_reviews=[r.model_dump() for r in review.draft_fact_reviews],
            profile_reviews=[r.model_dump() for r in review.profile_reviews], physician_grouping=grouping,
            profile_only_fact_keys=[key for item in review.profile_reviews
                                    if item.outcome=='corrected' for key in item.fact_keys])
        if grouping['rejected_groups'] or grouping['fallback_fact_indices']:
            audit['presentation_status'] = 'partial_fallback'
            record_fallback('summary_display','reviewed_atomic_facts','SUMMARY_GROUP_REPAIR_INCOMPLETE')
        else:
            audit['presentation_status'] = 'synthesized'
        protected = set(refined.safety_flags + list(state['interview_data'].get('safety_flags') or []))
        patient_groups, patient_audit = semantic_display_groups(
            refined, 'patient', protected, strict_vocabulary=True)
        symptoms = sum(_patient_topic(refined.facts[i]) == 'Symptoms'
                       for i in patient_audit['fallback_fact_indices'])
        symptoms += sum(_patient_topic(next(f for f in refined.facts
            if f.display_id == g.fact_keys[0])) == 'Symptoms' for g in patient_groups)
        # Bounded presentation-only refinement. Seven is a soft preference,
        # not a limit: any ungrouped fact remains visible after this attempt.
        orientation_sources = {turn for f in refined.facts if f.category == 'chief_complaint'
                               for turn in f.source_turn_ids}
        orientation_overlap = any(f.category == 'history_of_present_illness'
            and orientation_sources.intersection(f.source_turn_ids) for f in refined.facts)
        needs_refinement = (patient_audit['rejected_groups'] or symptoms > 7 or orientation_overlap
                            or any(len(g.text.split()) > 75 for g in patient_groups))
        if needs_refinement:
            partitions = {}
            eligible = [f for f in refined.facts if _patient_eligible(f, protected)]
            for fact in eligible:
                status = 'known' if fact.status.value in {'reported', 'denied'} else fact.status.value
                topic = _patient_topic(fact)
                thread = ('symptoms' if topic == 'Symptoms'
                    else _patient_thread(fact) or 'single:' + str(fact.display_id))
                intervention = fact.category == 'medications' and fact.history_element == 'intervention'
                key = (topic, status, thread, intervention)
                partitions.setdefault(key, []).append(fact.display_id)
            token3 = TRACE.set({**(TRACE.get() or {}), 'model_purpose': 'summary_patient_display'})
            presentation = dict(attempted=True, maximum_calls=2, symptoms_bullets_before=symptoms, attempts=[])
            try:
                patient_request = dict(mode='patient_display_repair',
                        facts=[dict(display_id=f.display_id, category=f.category,
                            status=f.status.value, display_role=f.display_role,
                            patient_text=f.patient_text or f.statement,
                            patient_merge_key=f.patient_merge_key,
                            history_element=f.history_element) for f in eligible],
                        required_partitions=[dict(topic=topic, status=status,
                            semantic_thread=thread, current_intervention=intervention, fact_keys=keys)
                            for (topic,status,thread,intervention), keys in partitions.items()],
                        allowed_content_vocabulary=sorted(set().union(
                            *(_patient_merge_vocabulary(f.patient_text or f.statement) for f in eligible))))
                repaired = model.llm.generate_structured(system_prompt=load_prompt('patient_summary_merge.txt'),
                    user_prompt=json.dumps(patient_request, ensure_ascii=False), response_model=SummaryDisplayRepair)
                presentation['candidate_groups'] = [g.model_dump(mode='json') for g in repaired.display_groups]
                candidate = refined.model_copy(deep=True)
                candidate.display_groups = ([g for g in refined.display_groups if g.audience=='physician']
                    + [g for g in repaired.display_groups if g.audience=='patient'])
                candidate_groups, candidate_audit = semantic_display_groups(
                    candidate, 'patient', protected, strict_vocabulary=True)
                presentation['attempts'].append(dict(groups=presentation['candidate_groups'], grouping=candidate_audit))
                if candidate_audit['rejected_groups'] or candidate_audit['fallback_fact_indices']:
                    # One targeted display-only retry with precise coverage
                    # diagnostics. Never regenerate clinical facts for style.
                    record_model_retry()
                    patient_request.update(previous_groups=presentation['candidate_groups'],
                        repair_errors=candidate_audit['rejected_groups'],
                        uncovered_fact_keys=[candidate.facts[i].display_id
                            for i in candidate_audit['fallback_fact_indices']])
                    second = model.llm.generate_structured(system_prompt=load_prompt('patient_summary_merge.txt'),
                        user_prompt=json.dumps(patient_request, ensure_ascii=False), response_model=SummaryDisplayRepair)
                    alternative = refined.model_copy(deep=True)
                    alternative.display_groups = ([g for g in refined.display_groups if g.audience=='physician']
                        + [g for g in second.display_groups if g.audience=='patient'])
                    second_groups, second_audit = semantic_display_groups(
                        alternative, 'patient', protected, strict_vocabulary=True)
                    presentation['attempts'].append(dict(groups=[g.model_dump(mode='json')
                        for g in second.display_groups], grouping=second_audit))
                    if ((len(second_audit['fallback_fact_indices']), len(second_audit['rejected_groups']))
                            < (len(candidate_audit['fallback_fact_indices']), len(candidate_audit['rejected_groups']))):
                        candidate, candidate_groups, candidate_audit = alternative, second_groups, second_audit
                        presentation['candidate_groups'] = [g.model_dump(mode='json') for g in second.display_groups]
                candidate_symptoms = sum(_patient_topic(candidate.facts[i]) == 'Symptoms'
                    for i in candidate_audit['fallback_fact_indices'])
                candidate_symptoms += sum(_patient_topic(next(f for f in candidate.facts
                    if f.display_id == g.fact_keys[0])) == 'Symptoms' for g in candidate_groups)
                # Completeness/coherence outrank compactness. Splitting an
                # unrelated background bundle or a dense symptom paragraph
                # may legitimately increase the number of bullets.
                if (not candidate_groups or len(candidate_audit['fallback_fact_indices'])
                        > len(patient_audit['fallback_fact_indices'])):
                    presentation.update(result='original_groups_and_atomic_fallback',
                                        rejected_grouping=candidate_audit)
                else:
                    refined.display_groups = candidate.display_groups
                    presentation.update(result=('grouped' if not candidate_audit['rejected_groups']
                        and not candidate_audit['fallback_fact_indices']
                        else 'partial_grouping_with_atomic_fallback'), grouping=candidate_audit,
                        symptoms_bullets_after=candidate_symptoms,
                        selection_policy='coherence_and_complete_coverage_not_minimum_bullet_count')
            except Exception as exc:
                presentation.update(result='original_groups_and_atomic_fallback', error=type(exc).__name__)
            finally:
                TRACE.reset(token3)
            audit['patient_display_refinement'] = presentation
        refined = _rebuild_visible_summary(state,refined)
        valid_groups, _ = semantic_display_groups(refined,'physician',strict_vocabulary=True)
        narrative_keys = {f.display_id for f in refined.facts
                          if f.category == 'history_of_present_illness'
                          and f.status.value in {'reported','denied'}}
        narrative = [g.text for g in valid_groups if set(g.fact_keys) <= narrative_keys]
        if narrative:
            refined.concise_narrative = ' '.join(narrative)
        return output.model_copy(update={'clinician_summary':refined})
    finally:
        TRACE.reset(token)
