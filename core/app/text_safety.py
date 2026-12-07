"""Evidence-backed text safety screening before ordinary interview generation."""
from __future__ import annotations
from typing import Literal
import re
import unicodedata

from pydantic import BaseModel, ConfigDict


TEXT_SAFETY_VERSION = 'model-screen-v10-2026-12-02'

BARE_WHEEZE_REPORT = re.compile(
    r"(?:yes,? )?(?:(?:there(?: is|'s)|i (?:can hear|hear|have|notice)) (?:a )?"
    r"(?:whistling|wheezing)(?: (?:sound|noise))?"
    r"|(?:i am|i'm) (?:wheezing|whistling)"
    r"|(?:wheezing|whistling)(?: (?:sound|noise))?)"
    r"(?: (?:when i breathe|when breathing|in my chest))?[.!?]*",
    re.IGNORECASE,
)


class SafetyEvidenceError(ValueError):
    """Rejected evidence with a fixed, non-patient error description."""

    def __init__(self, message, *, evidence_review=()):
        super().__init__(message)
        self.evidence_review = evidence_review


class SymptomEvidence(BaseModel):
    model_config = ConfigDict(extra='forbid')
    turn_id: str
    quote: str


class SafetyConditionOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    condition_id: str
    presence: Literal['present', 'absent', 'unknown']
    evidence: list[SymptomEvidence]


class SafetyFindingOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    rule_id: str
    presence: Literal['present', 'absent', 'unknown']
    temporality: Literal['current', 'historical', 'resolved', 'unknown']
    subject: Literal['patient', 'other', 'unknown']
    evidence: list[SymptomEvidence]
    evidence_status: Literal['sufficient', 'needs_clarification', 'not_met']
    conditions: list[SafetyConditionOutput]
    missing_conditions: list[str]


class TextSafetyOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    findings: list[SafetyFindingOutput]
    suggested_level: Literal['L3', 'L4'] | None
    needs_clarification: bool
    clarification_question: str | None


# 功能：仅统一等价标点、Unicode组合形式及空白，保留原始记录和临床文字数值。
def normalize_evidence_text(text):
    punctuation = str.maketrans({'’': "'", '‘': "'", 'ʼ': "'", '“': '"', '”': '"',
        '＇': "'", '＂': '"', '，': ',', '：': ':', '；': ';', '！': '!', '？': '?',
        '（': '(', '）': ')', '–': '-', '—': '-', '…': '...'})
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', text).translate(punctuation)).strip()


# 功能：按真实轮次核对引用，允许排版差异，但不接受改写、错误数值或新增否定词。
def validate_quotes(evidence, turns):
    for ref in evidence:
        quote = normalize_evidence_text(ref.quote)
        if not quote or ref.turn_id not in turns or quote not in normalize_evidence_text(turns[ref.turn_id]):
            raise SafetyEvidenceError('Safety evidence does not match the patient text after formatting normalization.')


# 功能：独立核对设备轮次及原始指标值，不能把伪造测量当作患者证据。
def validate_measurement_quotes(evidence, measurements):
    for ref in evidence:
        values = measurements[ref.turn_id].get('measurements', {})
        allowed = {f'{metric}: {value}' for metric, value in values.items()}
        if normalize_evidence_text(ref.quote) not in {normalize_evidence_text(text) for text in allowed}:
            raise SafetyEvidenceError('Safety measurement evidence does not match the device record.')


# 功能：按规则条件组合计算证据完整性，未知条件不能被当成阴性或已满足。
def assess_conditions(finding, requirement, level, turns, measurements=None):
    definitions = requirement['conditions']
    statuses = {name: 'unknown' for name in definitions}
    seen = set()
    clarify_wheeze = False
    for condition in finding.conditions:
        if condition.condition_id not in definitions or condition.condition_id in seen:
            raise SafetyEvidenceError('Unknown or duplicate safety condition.')
        seen.add(condition.condition_id)
        patient_refs = [ref for ref in condition.evidence if ref.turn_id not in (measurements or {})]
        device_refs = [ref for ref in condition.evidence if ref.turn_id in (measurements or {})]
        validate_quotes(patient_refs, turns)
        validate_measurement_quotes(device_refs, measurements or {})
        presence = condition.presence
        # 缺少支持证据时保留未知；正常数值不能否定危险症状或证明整体稳定。
        if not patient_refs:
            presence = 'unknown'
        # 单纯报告哨音只能证明出现过，不能支持持续性喘鸣。
        if (finding.rule_id == 'RF006' and condition.condition_id == 'persistent_wheeze'
                and presence != 'absent' and patient_refs
                and all(BARE_WHEEZE_REPORT.fullmatch(normalize_evidence_text(ref.quote)) for ref in patient_refs)):
            presence = 'unknown'
            clarify_wheeze = True
        statuses[condition.condition_id] = presence
    if any(name not in definitions for name in finding.missing_conditions):
        raise SafetyEvidenceError('Unknown missing safety condition.')
    groups = requirement['level_requirements'][level]
    if any(all(statuses[name] == 'present' for name in group) for group in groups):
        # 整条规则仍由单个字段表示时，模型明确要求澄清意味着描述尚未确认。
        if requirement.get('granularity') == 'catalog_trigger' and finding.evidence_status == 'needs_clarification':
            return 'needs_clarification', finding.missing_conditions, statuses
        return 'sufficient', [], statuses
    if (level == 'L3' and statuses.get('persistent_wheeze') == 'unknown'
            and (clarify_wheeze or finding.missing_conditions == ['persistent_wheeze'])):
        return 'needs_clarification', ['persistent_wheeze'], statuses
    possible = [group for group in groups if all(statuses[name] != 'absent' for name in group)]
    if not possible:
        return 'not_met', [], statuses
    closest = min(possible, key=lambda group: sum(statuses[name] == 'unknown' for name in group))
    missing = [name for name in closest if statuses[name] == 'unknown']
    return 'needs_clarification', missing, statuses


# 功能：检查引用是否来自检查点之后，且不是旧患者文本中的重复片段。
def has_fresh_patient_quote(evidence, turns, cutoff_index, old_texts):
    turn_ids = list(turns)
    for ref in evidence:
        if ref.turn_id not in turns or turn_ids.index(ref.turn_id) <= cutoff_index:
            continue
        quote = normalize_evidence_text(ref.quote)
        if quote and not any(quote in old for old in old_texts):
            return True
    return False


# 功能：已待澄清的规则只能由新增患者证据补齐条件，旧引用重新评级不算新证据。
def has_new_condition_evidence(finding, requirement, level, statuses, previous, turns):
    turn_ids = list(turns)
    cutoff = previous.get('last_patient_turn_id')
    cutoff_index = turn_ids.index(cutoff) if cutoff in turns else len(turn_ids) - 2
    old_texts = [normalize_evidence_text(turns[name]) for name in turn_ids[:cutoff_index + 1]]
    conditions = {condition.condition_id: condition for condition in finding.conditions}
    prior_statuses = previous.get('condition_statuses', {})
    for group in requirement['level_requirements'][level]:
        if not all(statuses[name] == 'present' for name in group):
            continue
        changed_conditions = [name for name in group if prior_statuses.get(name) != 'present']
        if not changed_conditions:
            # 症状已确认但时间或对象曾未知时，新回答可在发现层补充这些信息。
            metadata = {'temporality', 'subject', 'presence'}
            if metadata.intersection(previous.get('missing_conditions', [])):
                if has_fresh_patient_quote(finding.evidence, turns, cutoff_index, old_texts):
                    return True
            continue
        if all(has_fresh_patient_quote(conditions[name].evidence, turns, cutoff_index, old_texts)
               for name in changed_conditions):
            return True
    return False


# 功能：按未获知且尚未问过的主题选择呼吸追问，不把筛查维度当作累计升级门槛。
def respiratory_followup(requirement, statuses, asked_topics, missing_conditions=()):
    policy = requirement['followup_policy']
    breathing_conditions = {'new_or_worsening_breathlessness', 'unexplained_breathlessness',
                            'disproportionate_breathlessness', 'reduced_exercise_tolerance', 'characterized_breathlessness'}
    if not breathing_conditions.intersection(missing_conditions):
        for condition, question in policy['branch_questions'].items():
            if condition in missing_conditions and condition not in asked_topics:
                return dict(id=condition, question=question)
        if missing_conditions == ['persistent_wheeze']:
            return None
    # 活动性气促已明确时自然接问活动后的恢复，不能用“静息还好”代替。
    if (statuses.get('exertional_breathlessness_reported') == 'present'
            and statuses.get('rest_recovery_assessed') != 'present'
            and 'rest_recovery' not in asked_topics):
        return next(topic for topic in policy['topics'] if topic['id'] == 'rest_recovery')
    for topic in policy['topics']:
        if topic['id'] in asked_topics or statuses.get(topic['assessed_condition']) == 'present':
            continue
        if topic['id'] == 'baseline' and statuses.get('new_or_worsening_breathlessness') in ('present', 'absent'):
            continue
        if topic['id'] == 'exertion' and statuses.get('characterized_breathlessness') == 'present':
            continue
        return topic
    return None


# 功能：在指定等级核对条件、当前患者和新增证据。
def review_finding_level(finding, requirement, level, turns, measurements, applicable, previous):
    status, missing, statuses = assess_conditions(finding, requirement, level, turns, measurements)
    if finding.temporality in ('historical', 'resolved') or finding.subject == 'other' or not applicable:
        status, missing = 'not_met', []
    elif finding.temporality == 'unknown' or finding.subject == 'unknown':
        status = 'needs_clarification'
        missing = missing + [key for key in ('temporality', 'subject') if getattr(finding, key) == 'unknown']
    elif finding.presence == 'unknown' and status == 'sufficient':
        status = 'needs_clarification'
        missing = missing + ['presence']
    elif status == 'sufficient' and (finding.presence == 'absent' or finding.evidence_status == 'not_met'):
        raise SafetyEvidenceError('The finding contradicts its supported safety conditions.')
    blocked_old_evidence = False
    if status == 'sufficient' and previous and not has_new_condition_evidence(
            finding, requirement, level, statuses, previous, turns):
        status = 'needs_clarification'
        missing = previous.get('missing_conditions', [])
        blocked_old_evidence = True
    review = dict(rule_id=finding.rule_id, level=level, evidence_status=status,
                  missing_conditions=missing, condition_statuses=statuses)
    if blocked_old_evidence:
        review['continuity_reason'] = 'No new patient evidence supports the previously unresolved conditions.'
        # 保留上轮未知状态，避免下一轮把本次被拦截的阳性当作已确认。
        review['condition_statuses'] = previous.get('condition_statuses', {})
    return review


# 功能：用规则自身的条件检查建议等级，必要时核对较低等级。
def review_candidate(finding, suggested_level, requirements, rules, context, turns, measurements, unresolved_concerns):
    applicable = (finding.rule_id not in ('RF026', 'RF027', 'RF028')
                  or rules._profile_allowed('pregnant_or_postpartum', context))
    if finding.rule_id in ('RF029', 'RF030', 'RF031'):
        applicable = rules._profile_allowed('age_under_18', context)
    if finding.rule_id == 'RF029':
        days = context.get('age_days')
        applicable = applicable and context.get('age') == 0 and isinstance(days, (int, float)) and not isinstance(days, bool) and 0 <= days < 90
    requirement = requirements[finding.rule_id]
    levels = [level for level in ('L4', 'L3') if level in requirement['level_requirements']
              and (suggested_level == 'L4' or level == suggested_level)]
    candidates = levels or [next(iter(requirement['level_requirements']))]
    previous = (unresolved_concerns or {}).get(finding.rule_id)
    reviews = [review_finding_level(finding, requirement, level, turns, measurements, applicable, previous)
               for level in candidates]
    return next((review for review in reviews if review['evidence_status'] == 'sufficient'), reviews[0])


# 功能：按逐规则证据完整性分流，关键条件不足时追问，不因暂定等级直接升级。
def validate_screen(screen, transcript, rules, context, unresolved_concerns=None, clarified_rule_ids=None,
                    clarification_topics=None, *, retry_invalid=True):
    turns = {t['turn_id']: t['text'] for t in transcript if t.get('speaker') == 'patient'}
    measurements = {t['turn_id']: t for t in transcript if t.get('speaker') == 'device'}
    rule_map = {r['id']: r for r in rules.rules['system_rules']}
    requirements = rules.evidence_requirements['rules']
    confirmed = []
    unresolved = []
    reviews = []
    invalid = []
    for finding in screen.findings:
        try:
            if finding.rule_id not in rule_map or not finding.evidence:
                raise SafetyEvidenceError('Unknown rule or missing patient evidence.')
            validate_quotes(finding.evidence, turns)
            review = review_candidate(finding, screen.suggested_level, requirements, rules, context,
                                      turns, measurements, unresolved_concerns)
        except SafetyEvidenceError as exc:
            review = dict(rule_id=finding.rule_id, evidence_status='invalid_evidence', error=str(exc),
                          missing_conditions=[], condition_statuses={})
            invalid.append(review)
        reviews.append(review)
        status = review['evidence_status']
        if status == 'needs_clarification':
            unresolved.append(finding.rule_id)
        elif status == 'sufficient' and (screen.suggested_level != 'L3' or review['level'] == 'L3'):
            confirmed.append((review['level'], rule_map[finding.rule_id], finding))

    level = max((match[0] for match in confirmed), default=None) if screen.suggested_level else None
    if not level and invalid and (retry_invalid or not unresolved):
        raise SafetyEvidenceError(invalid[0]['error'], evidence_review=reviews)
    # 任意规则已有充分升级证据时立即执行，其他候选未知不能阻挡L3或L4。
    if not level and (unresolved or screen.needs_clarification):
        question = None if invalid else screen.clarification_question
        if not question or not question.strip():
            if not unresolved:
                raise SafetyEvidenceError('A safety clarification requires a question.')
            question = requirements[unresolved[0]]['clarification_question']
        # RF006按未解决主题追问，其他规则保留原有一次额度；每次只消耗实际目标。
        respiratory = next((review for review in reviews if review['rule_id'] == 'RF006'
                            and review['evidence_status'] == 'needs_clarification'), None)
        asked_topics = (clarification_topics or {}).get('RF006', [])
        finding = next((item for item in screen.findings if item.rule_id == 'RF006'), None)
        topic = None
        if respiratory:
            missing = respiratory['missing_conditions']
            followup_conditions = ['persistent_wheeze'] if 'persistent_wheeze' in missing else finding.missing_conditions
            topic = respiratory_followup(requirements['RF006'], respiratory['condition_statuses'], asked_topics, followup_conditions)
        targets = unresolved
        if clarified_rule_ids is not None:
            unasked = [rule_id for rule_id in unresolved if rule_id not in clarified_rule_ids]
            if not unasked and 'RF006' in unresolved and topic:
                unasked = ['RF006']
            targets = unasked[:1] or unresolved[:1]
            if unasked and unasked[0] != unresolved[0]:
                question = requirements[unasked[0]]['clarification_question']
        target = targets[0] if targets else None
        if target == 'RF006' and topic:
            question = topic['question']
        result = dict(action='ask_question', question=question, safety_clarification=True,
                      safety_rule_ids=targets, evidence_review=reviews)
        if target == 'RF006':
            result['safety_clarification_topic'] = topic['id'] if topic else None
        return result
    if level:
        matches = [(rule, finding) for match_level, rule, finding in confirmed if match_level == level]
        evidence_turns = {
            ref.turn_id for _, finding in matches for ref in finding.evidence
        } | {
            ref.turn_id for _, finding in matches for condition in finding.conditions
            if condition.presence == 'present' for ref in condition.evidence if ref.turn_id in turns
        }
        return dict(action='enter_alert', level=level,
            requires_immediate_action=level == 'L4',
            reason='Model safety screen: ' + '; '.join(rule['id'] + ': ' + rule['trigger'] for rule, _ in matches),
            rule_version=rules.rules['rule_set_id'] + '/' + TEXT_SAFETY_VERSION + '/' + rules.evidence_requirements['version'],
            source_turn_ids=sorted(evidence_turns), safety_origin='model_screen',
            matched_rule_ids=[rule['id'] for rule, _ in matches], evidence_review=reviews)
    if screen.suggested_level:
        raise SafetyEvidenceError('The proposed level is unsupported by confirmed rules.')
    if any('L2' not in rule['level'] for _, rule, _ in confirmed):
        raise SafetyEvidenceError('Confirmed red flags require escalation or clarification.')
    return None
