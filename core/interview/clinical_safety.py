from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any
from .pediatric_blood_pressure import PediatricBloodPressureReference


RULES_DIR = Path(__file__).with_name("clinical_rules")


class SafetyAction(str, Enum):
    ACCEPT = "accept"
    REPEAT = "repeat"
    FLAG = "flag"
    ESCALATE = "escalate"


@dataclass
class SafetyFinding:
    code: str
    status: str
    message: str
    level: str | None = None
    metric: str | None = None
    value: float | None = None
    confirmed_level: str | None = None
    reference: dict[str, Any] | None = None

    # 功能：把安全发现转换为可序列化字段，便于写入会话记录。
    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "status": self.status,
            "message": self.message,
            "level": self.level,
            "metric": self.metric,
            "value": self.value,
            "confirmed_level": self.confirmed_level,
            "reference": self.reference,
        }


@dataclass
class SafetyAssessment:
    action: SafetyAction = SafetyAction.ACCEPT
    findings: list[SafetyFinding] = field(default_factory=list)
    safety_flags: list[str] = field(default_factory=list)
    repeat_instruction: str | None = None

    # 功能：根据安全动作判断是否需要人工核对。
    @property
    def review_required(self) -> bool:
        return self.action in {SafetyAction.FLAG, SafetyAction.ESCALATE}


# 功能：从规则文件读取已有临床配置，不在接口层另写阈值。
def _load_rules(filename: str) -> dict[str, Any]:
    return json.loads((RULES_DIR / filename).read_text(encoding="utf-8"))


# 功能：从已有值读取数字，无法解析时返回未知而非零。
def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"[-+]?\d+(?:\.\d+)?", str(value))
    return float(match.group()) if match else None


# 功能：从文本中读取收缩压和舒张压，不将无法解析的值当作正常读数。
def _blood_pressure(value: Any) -> tuple[float, float] | None:
    match = re.search(r"(\d{2,3})\s*/\s*(\d{2,3})", str(value))
    if not match:
        return None
    return float(match.group(1)), float(match.group(2))


# 功能：执行规则配置指定的数值比较，供阈值判断复用。
def _compare(value: float, operator: str, threshold: float) -> bool:
    return {
        "<": value < threshold,
        "<=": value <= threshold,
        ">": value > threshold,
        ">=": value >= threshold,
        "==": value == threshold,
    }[operator]


class MeasurementSafetyEngine:
    # 功能：加载已有测量规则，为质量检查和复测决策提供配置。
    def __init__(self, rules: dict[str, Any] | None = None):
        self.rules = rules or _load_rules("measurement_rules.json")
        reference_file = self.rules.get("pediatric_bp_reference_policy", {}).get(
            "reference_file", "pediatric_bp_aap2017.json")
        self.pediatric_bp = PediatricBloodPressureReference(reference_file=RULES_DIR / reference_file)

    # 功能：根据已授权人群资料选择已有测量规则分组。
    def profile(self, context: dict[str, Any]) -> str:
        pregnancy_values = (
            context.get("pregnant"),
            context.get("is_pregnant"),
            context.get("pregnancy_status"),
        )
        if any(
            value is True
            or (isinstance(value, str) and value.lower().strip() in {"pregnant", "yes", "confirmed"})
            for value in pregnancy_values
        ):
            return "pregnant"
        age = self._age_years(context)
        if age is not None and age < 18:
            return "pediatric"
        return "adult"

    # 功能：从授权背景中的岁、月或日龄提取年龄，缺失时保持未知。
    @staticmethod
    def _age_years(context: dict[str, Any]) -> float | None:
        for key in ("age", "age_years"):
            value = _number(context.get(key))
            if value is not None:
                return value
        months = _number(context.get("age_months"))
        if months is not None:
            return months / 12
        days = _number(context.get("age_days"))
        if days is not None:
            return days / 365.25
        return None

    # 功能：从已提供的年龄资料计算日龄，供已有年龄分层规则使用。
    @classmethod
    def _age_days(cls, context: dict[str, Any]) -> float | None:
        days = _number(context.get("age_days"))
        if days is not None:
            return days
        months = _number(context.get("age_months"))
        if months is not None:
            return months * 30.4375
        years = cls._age_years(context)
        return years * 365.25 if years is not None else None

    # 功能：把设备提供的指标别名规范化为规则引擎可识别的指标。
    def _extract_metrics(self, measurements: dict[str, Any]) -> dict[str, float]:
        aliases = self.rules["metric_aliases"]
        lowered = {str(key).lower().replace("₂", "2"): value for key, value in measurements.items()}
        output: dict[str, float] = {}
        for canonical, keys in aliases.items():
            for key in keys:
                normalized_key = key.lower().replace("₂", "2")
                if normalized_key not in lowered:
                    continue
                raw = lowered[normalized_key]
                if canonical == "blood_pressure":
                    parsed = _blood_pressure(raw)
                    if parsed:
                        output["systolic_bp"], output["diastolic_bp"] = parsed
                else:
                    parsed = _number(raw)
                    if parsed is not None:
                        output[canonical] = parsed
                break
        return output

    # 功能：按配置检查读数是否位于该规则的正常范围。
    @staticmethod
    def _is_normal(value: float, normal: dict[str, Any]) -> bool:
        if "min" in normal and value < float(normal["min"]):
            return False
        if "max" in normal and value > float(normal["max"]):
            return False
        if "min_exclusive" in normal and value <= float(normal["min_exclusive"]):
            return False
        if "max_exclusive" in normal and value >= float(normal["max_exclusive"]):
            return False
        return True

    # 功能：查找命中的危急测量阈值，供无需等待复测的升级判断使用。
    @staticmethod
    def _critical(value: float, rule: dict[str, Any]) -> dict[str, Any] | None:
        for item in rule.get("critical", []):
            if _compare(value, item["operator"], float(item["value"])):
                return item
        return None

    # 功能：查找配置中命中的阈值分支，用于普通异常和复测判断。
    @staticmethod
    def _threshold(
        value: float, rule: dict[str, Any], key: str
    ) -> dict[str, Any] | None:
        for item in rule.get(key, []):
            if _compare(value, item["operator"], float(item["value"])):
                return item
        return None

    # 功能：查找读数所属的可记录临床范围，避免对普通异常无条件要求复测。
    @staticmethod
    def _accepted_clinical_range(
        value: float, rule: dict[str, Any]
    ) -> dict[str, Any] | None:
        for item in rule.get("accepted_clinical_ranges", []):
            if "min" in item and value < float(item["min"]):
                continue
            if "max" in item and value > float(item["max"]):
                continue
            return item
        return None

    # 功能：按已有儿科年龄分层选择心率规则，不生成新的临床阈值。
    def _pediatric_hr_rule(
        self, context: dict[str, Any]
    ) -> dict[str, Any] | None:
        age_days = self._age_days(context)
        age_years = self._age_years(context)
        for band in self.rules["profiles"]["pediatric"]["heart_rate_age_bands"]:
            if "min_age_days" in band:
                if age_days is None:
                    continue
                if band["min_age_days"] <= age_days <= band["max_age_days"]:
                    return {
                        "unit": "bpm",
                        "normal": {
                            "min": band["normal_min"],
                            "max": band["normal_max"],
                        },
                        "critical": [],
                    }
            elif age_years is not None and band["min_age_years"] <= age_years <= band["max_age_years"]:
                return {
                    "unit": "bpm",
                    "normal": {
                        "min": band["normal_min"],
                        "max": band["normal_max"],
                    },
                    "critical": [],
                }
        return None

    # 功能：检查设备读数的质量、阈值和重复次数，给出继续、复测、提示或升级结果。
    def assess(
        self,
        *,
        device: str,
        measurements: dict[str, Any],
        quality_status: str | None,
        patient_context: dict[str, Any],
        prior_abnormal_counts: dict[str, int],
        confirmed_repeat: bool | None = None,
    ) -> SafetyAssessment:
        poor_quality = (quality_status or "").lower().strip() in {
            "invalid",
            "poor",
            "error",
            "failed",
            "unreliable",
        }
        if poor_quality:
            finding = SafetyFinding(
                code="measurement_quality_invalid",
                status="repeat_required",
                message=f"{device} reported an invalid or unreliable reading.",
            )
            if prior_abnormal_counts.get(f"{device}:quality", 0) >= 1:
                finding.status = "persistent_quality_failure"
                return SafetyAssessment(
                    action=SafetyAction.FLAG,
                    findings=[finding],
                    safety_flags=[self._flag_text(finding)],
                )
            return SafetyAssessment(
                action=SafetyAction.REPEAT,
                findings=[finding],
                repeat_instruction=self._repeat_instruction(device),
            )

        if device in {"stethoscope", "otoscope"}:
            # Capture and clinician findings are retained for review, never graded by the intake AI.
            return SafetyAssessment()
        if device in {"stadiometer", "weighing_scale", "spirometer"}:
            return SafetyAssessment()

        metrics = self._extract_metrics(measurements)
        if not metrics:
            finding = SafetyFinding(
                code="measurement_not_parseable",
                status="repeat_required",
                message=f"No supported numeric {device} reading could be parsed.",
            )
            if prior_abnormal_counts.get(f"{device}:quality", 0) >= 1:
                finding.status = "persistent_quality_failure"
                return SafetyAssessment(
                    action=SafetyAction.FLAG,
                    findings=[finding],
                    safety_flags=[self._flag_text(finding)],
                )
            return SafetyAssessment(
                action=SafetyAction.REPEAT,
                findings=[finding],
                repeat_instruction=self._repeat_instruction(device),
            )

        profile = self.profile(patient_context)
        age_years = self._age_years(patient_context)
        age_days = self._age_days(patient_context)
        findings: list[SafetyFinding] = []
        abnormal_metrics: list[str] = []
        critical = False

        if device == "blood_pressure_monitor" and profile == "adult" and age_years is None:
            finding = SafetyFinding(code="bp_age_required", status="not_evaluable", level="review",
                                    message="Blood-pressure reference selection requires the patient's age; adult thresholds were not applied.")
            return SafetyAssessment(action=SafetyAction.FLAG, findings=[finding],
                                    safety_flags=[self._flag_text(finding)])

        if profile == "pediatric" and age_years is not None and age_years < 13 and (
            "systolic_bp" in metrics or "diastolic_bp" in metrics
        ):
            reference = self.pediatric_bp.classify(
                age_years=age_years, sex=patient_context.get("sex"),
                height_cm=patient_context.get("height_cm"),
                systolic=metrics.get("systolic_bp"), diastolic=metrics.get("diastolic_bp"))
            reference["height_measurement_id"] = patient_context.get("height_measurement_id")
            category = reference["category"]
            if category in {"not_evaluable", "boundary_uncertain"}:
                findings.append(SafetyFinding(
                    code="pediatric_bp_requires_percentiles", status="not_evaluable", level="review",
                    message="Pediatric BP needs review: " + reference["reason"] + ".",
                    reference=reference))
            elif category == "below_high_bp_thresholds":
                findings.append(SafetyFinding(
                    code="pediatric_bp_below_high_thresholds", status="clinical_finding",
                    message="This reading is below pediatric high-BP thresholds; hypotension is not evaluated by this table.",
                    reference=reference))
            else:
                abnormal_metrics.append("blood_pressure")
                findings.append(SafetyFinding(
                    code="pediatric_bp_" + category, status="abnormal", level="review_after_confirmation",
                    metric="blood_pressure", value=metrics["systolic_bp"],
                    message="Pediatric BP reading classification: " + category + "; confirm measurement technique and obtain clinician review. This is not a diagnosis.",
                    reference=reference))

        for metric, value in metrics.items():
            rule: dict[str, Any] | None = None
            if profile == "adult":
                rule = self.rules["profiles"]["adult"]["rules"].get(metric)
            elif profile == "pregnant":
                rule = self.rules["profiles"]["pregnant"]["rules"].get(metric)
            elif profile == "pediatric":
                if metric == "pulse_rate":
                    rule = self._pediatric_hr_rule(patient_context)
                elif metric in {"systolic_bp", "diastolic_bp"}:
                    if age_years is not None and age_years >= 13:
                        rule = self.rules["profiles"]["pediatric"]["rules"].get(
                            f"{metric}_age_13_17"
                        )
                else:
                    rule = self.rules["profiles"]["pediatric"]["rules"].get(metric)
            if rule is None:
                continue

            critical_rule = self._critical(value, rule)
            if critical_rule:
                critical = True
                findings.append(
                    SafetyFinding(
                        code=critical_rule["code"],
                        status="critical",
                        level=critical_rule["level"],
                        metric=metric,
                        value=value,
                        message=f"Critical {metric} reading: {value} {rule['unit']}.",
                    )
                )
            elif repeat_rule := self._threshold(value, rule, "repeat_thresholds"):
                abnormal_metrics.append(metric)
                findings.append(
                    SafetyFinding(
                        code=repeat_rule["code"],
                        status="abnormal",
                        level=repeat_rule.get("level", "review"),
                        confirmed_level=repeat_rule.get("confirmed_level"),
                        metric=metric,
                        value=value,
                        message=(
                            f"Extreme {metric} reading requires one confirmation: "
                            f"{value} {rule['unit']}."
                        ),
                    )
                )
            elif clinical_range := self._accepted_clinical_range(value, rule):
                findings.append(
                    SafetyFinding(
                        code=clinical_range["code"],
                        status="clinical_finding",
                        level="assess_symptoms",
                        metric=metric,
                        value=value,
                        message=(
                            f"Clinical finding to record and assess in context: "
                            f"{metric}={value} {rule['unit']}."
                        ),
                    )
                )
            elif not self._is_normal(value, rule["normal"]):
                abnormal_metrics.append(metric)
                findings.append(
                    SafetyFinding(
                        code=f"{profile}_abnormal_{metric}",
                        status="abnormal",
                        level="review",
                        metric=metric,
                        value=value,
                        message=f"Outside expected {profile} range: {metric}={value} {rule['unit']}.",
                    )
                )

        if profile == "pediatric" and "temperature_c" in metrics and age_days is not None:
            temperature = metrics["temperature_c"]
            if age_days < 90 and temperature >= 38:
                critical = True
                findings.append(
                    SafetyFinding(
                        code="infant_under_3_months_fever",
                        status="urgent",
                        level="L3",
                        metric="temperature_c",
                        value=temperature,
                        message="Infant under 3 months with measured temperature at least 38.0 °C.",
                    )
                )
            elif age_days <= 28 and temperature < 36:
                critical = True
                findings.append(
                    SafetyFinding(
                        code="newborn_temperature_instability",
                        status="urgent",
                        level="L3",
                        metric="temperature_c",
                        value=temperature,
                        message="Newborn temperature below 36.0 °C.",
                    )
                )

        if critical:
            flags = [self._flag_text(item) for item in findings if item.status in {"critical", "urgent"}]
            return SafetyAssessment(
                action=SafetyAction.ESCALATE,
                findings=findings,
                safety_flags=flags,
            )

        if findings and any(item.status == "not_evaluable" for item in findings):
            return SafetyAssessment(
                action=SafetyAction.FLAG,
                findings=findings,
                safety_flags=[self._flag_text(item) for item in findings],
            )

        if abnormal_metrics:
            # Only the agreed, explicitly non-pregnant adult BP policy supplies
            # confirmed levels. Pregnancy, pediatrics and low BP stay separate.
            adult_bp = (profile == "adult" and device == "blood_pressure_monitor"
                        and age_years is not None and age_years >= 18
                        and (patient_context.get("pregnancy_status") == "not_pregnant"
                             or (patient_context.get("sex") == "M"
                                 and patient_context.get("pregnancy_status") not in ("pregnant", "postpartum"))))
            persistent = all(
                prior_abnormal_counts.get(f"{device}:{metric}", 0) >= 1
                for metric in abnormal_metrics
            )
            prior_bp_abnormal = any(prior_abnormal_counts.get(f"{device}:{metric}", 0) >= 1
                                    for metric in ("systolic_bp", "diastolic_bp"))
            confirmation_valid = persistent if confirmed_repeat is None else (confirmed_repeat and prior_bp_abnormal)
            if adult_bp and confirmation_valid:
                confirmed_findings = [item for item in findings if item.confirmed_level]
                if confirmed_findings:
                    for item in confirmed_findings:
                        item.level = item.confirmed_level
                        item.status = "confirmed_abnormal"
                        item.message = (f"Confirmed abnormal {item.metric}: {item.value} mmHg; "
                                        f"safety level {item.level}.")
                    urgent = any(item.level == "L3" for item in confirmed_findings)
                    return SafetyAssessment(
                        action=SafetyAction.ESCALATE if urgent else SafetyAction.FLAG,
                        findings=findings,
                        safety_flags=[self._flag_text(item) for item in findings],
                    )
            if persistent:
                return SafetyAssessment(
                    action=SafetyAction.FLAG,
                    findings=findings,
                    safety_flags=[self._flag_text(item) for item in findings],
                )
            return SafetyAssessment(
                action=SafetyAction.REPEAT,
                findings=findings,
                repeat_instruction=self._repeat_instruction(device),
            )
        return SafetyAssessment(action=SafetyAction.ACCEPT, findings=findings)

    # 功能：生成对应设备的复测操作说明。
    @staticmethod
    def _repeat_instruction(device: str) -> str:
        return (
            f"Please repeat the {device.replace('_', ' ')} measurement once. "
            "Check placement or cuff size, minimize movement, and allow the patient "
            "to rest before repeating it."
        )

    # 功能：把规则发现格式化为人工核对提示，保留规则编号和原始说明。
    @staticmethod
    def _flag_text(finding: SafetyFinding) -> str:
        prefix = f"[{finding.level}] " if finding.level else ""
        return prefix + finding.code + ": " + finding.message



class RedFlagEngine:
    NEGATION = re.compile(
        r"\b(no|not|never|without|deny|denies|denied|don.t|do not|didn.t|"
        r"haven.t|hasn.t|isn.t|aren.t|wouldn.t\s+(?:really\s+)?say|would not\s+(?:really\s+)?say)\b",
        re.IGNORECASE,
    )

    # 功能：加载现有红旗规则，准备患者文字的确定性安全检查。
    def __init__(self, rules: dict[str, Any] | None = None, *, enabled: bool = True):
        self.enabled = enabled
        self.rules = rules or _load_rules("red_flag_rules.json")
        self.text_patterns = _load_rules("text_red_flag_patterns.json")
        self.evidence_requirements = _load_rules("text_safety_requirements.json")

    # 功能：判断当前授权背景是否满足某条人群限定规则的适用条件。
    @staticmethod
    def _profile_allowed(condition: str | None, context: dict[str, Any]) -> bool:
        if not condition:
            return True
        age = MeasurementSafetyEngine._age_years(context)
        if condition == "age_under_18":
            return age is not None and age < 18
        if condition == "pregnant_or_postpartum":
            values = (
                context.get("pregnant"),
                context.get("is_pregnant"),
                context.get("pregnancy_status"),
                context.get("postpartum"),
            )
            return any(
                value is True
                or (
                    isinstance(value, str)
                    and value.lower().strip()
                    in {"pregnant", "postpartum", "yes", "confirmed"}
                )
                for value in values
            )
        return False

    # 功能：用现有红旗规则检查患者新回答，命中危急条件时优先升级。
    def assess_message(
        self, message: str, patient_context: dict[str, Any]
    ) -> SafetyAssessment:
        # 只控制本地文本拦截；规则定义仍提供给模型，数值测量引擎不受影响。
        if not self.enabled:
            return SafetyAssessment()
        findings: list[SafetyFinding] = []
        for rule in self.rules["universal_first_pass"]:
            if not self._profile_allowed(rule.get("profile_condition"), patient_context):
                continue
            for pattern in rule.get("patterns", []):
                # 同一症状可能先被否定、随后又明确出现，逐次检查避免漏掉后者。
                matched = False
                # 通配符不得跨句吞掉后面的独立阳性表达。
                clause_pattern = pattern.replace('.*', r'[^.;!?。；！？\n]*')
                for match in re.finditer(clause_pattern, message, re.IGNORECASE):
                    if not self._negated(message, match.start()):
                        matched = True
                        break
                if not matched:
                    continue
                findings.append(
                    SafetyFinding(
                        code=rule["id"],
                        status="critical",
                        level=rule["level"],
                        message=rule["trigger"],
                    )
                )
                break
        # 词组组合只补充已有临床规则，不把孤立关键词当成诊断或新阈值。
        features = set()
        for name, pattern in self.text_patterns['features'].items():
            for match in re.finditer(pattern, message, re.IGNORECASE):
                if not self._negated(message, match.start()):
                    features.add(name)
                    break
        rule_map = {r['id']: r for r in self.rules['system_rules']}
        for item in self.text_patterns['rules']:
            if item['rule_id'] == 'RF031' and not self._profile_allowed('age_under_18', patient_context):
                continue
            if any(all(feature in features for feature in group) for group in item['any_of']):
                rule = rule_map[item['rule_id']]
                findings.append(SafetyFinding(code=rule['id'], status='critical', level=item['level'],
                                               message=rule['trigger']))
        if not findings:
            return SafetyAssessment()
        return SafetyAssessment(
            action=SafetyAction.ESCALATE,
            findings=findings,
            safety_flags=[MeasurementSafetyEngine._flag_text(item) for item in findings],
        )

    # 功能：根据当前对话和背景选择应交给模型参考的安全规则。
    def relevant_rules(
        self, transcript: list[dict[str, Any]], patient_context: dict[str, Any]
    ) -> dict[str, Any]:
        text = " ".join(
            str(item.get("text") or item.get("measurements") or "")
            for item in transcript
            if item.get("speaker") in {"patient", "device"}
        ).lower()
        system_rules = []
        for rule in self.rules["system_rules"]:
            if any(keyword.lower() in text for keyword in rule.get("keywords", [])):
                system_rules.append(rule)
        pathways = []
        for pathway in self.rules["triggered_pathways"]:
            tokens = pathway["pathway"].split("_")
            if any(token in text for token in tokens if len(token) >= 4):
                pathways.append(pathway)
        return {
            "global_policy": self.rules["global_policy"],
            "universal_first_pass": [
                {
                    "id": item["id"],
                    "domain": item["domain"],
                    "trigger": item["trigger"],
                    "level": item["level"],
                    "action": item["action"],
                }
                for item in self.rules["universal_first_pass"]
                if self._profile_allowed(item.get("profile_condition"), patient_context)
            ],
            "relevant_system_rules": system_rules,
            "triggered_pathways": pathways,
        }

    # 功能：检查症状触发词是否处于否定表达中，减少错误的规则命中。
    def _negated(self, message: str, start: int) -> bool:
        clause = re.split(r"[.;!?]", message[start:])[0]
        prefix = re.split(r"[.;!?]|\b(?:but|however)\b", message[:start], flags=re.IGNORECASE)[-1]
        if re.search(r"\b(?:last year|years ago|used to|history of|previously|resolved|no longer)\b", prefix + clause, re.IGNORECASE):
            if not re.search(r"\b(?:now|currently|today|again)\b", prefix + clause, re.IGNORECASE):
                return True
        # 外层“我不认为/不会说”可否定内部主谓句，不能在I'm等补语处丢掉否定。
        # 明确转折、换句或并列的新主语仍会结束这个范围，保留后续真正阳性。
        cognitive_prefix = re.split(
            r"[.;!?。；！？]|\b(?:but|however|yet)\b|"
            r"\b(?:and|or)\s+(?:I|he|she|they|the patient|my son|my daughter)\b|"
            r",\s*(?:I|he|she|they)\b", message[:start], flags=re.IGNORECASE)[-1]
        if re.search(
            r"\b(?:don['’]t|do not|didn['’]t|did not|wouldn['’]t|would not)\s+"
            r"(?:really\s+)?(?:think|believe|say)\b", cognitive_prefix, re.IGNORECASE):
            return True
        # 否定作用于完整分句和症状列举，不按字符数截断；转折或新的主谓句结束作用域。
        boundaries = (
            r"[.;!?。；！？]|\b(?:but|however|yet|now|currently)\b|"
            r"\b(?:and|or)\s+(?:I|he|she|they|the patient|my son|my daughter)\b|"
            r"\b(?:I|he|she|they)\s+(?:am|is|are|have|has)\b|"
            r"\b(?:I['’]m|he['’]s|she['’]s|they['’]re)\b"
        )
        window = re.split(boundaries, message[:start], flags=re.IGNORECASE)[-1]
        # 无尿和不褪色等自身含否定词的阳性症状，不应否定后续其他症状。
        window = re.sub(r"\b(?:(?:have|has) )?not urinated\b", "urinary retention", window, flags=re.IGNORECASE)
        return bool(self.NEGATION.search(window))
