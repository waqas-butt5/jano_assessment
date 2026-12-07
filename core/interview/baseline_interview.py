from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from threading import Lock
from time import perf_counter
from typing import Any, Callable, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError, computed_field, model_validator
from core.app.telemetry import record_fallback, record_model_retry
from .measurement_display import format_measurements, readings_from_turns, replace_measurement_points

from .config import Settings, get_settings
from .clinical_safety import (
    MeasurementSafetyEngine,
    RedFlagEngine,
    SafetyAction,
    SafetyAssessment,
)
from .complaint_protocol_retriever import retrieve_relevant_protocols
from .llm import LLMClient, create_llm_client, load_prompt
from .protocol_coverage_requirements import required_targets_for_protocols


DECISION_PROMPT_FILE = "baseline_decision_tracked.txt"
COMPLAINT_PROTOCOL_LIBRARY_FILE = "common_complaint_attention.txt"
DECISION_PROMPT_VERSION = (
    f"{DECISION_PROMPT_FILE}+retrieval:{COMPLAINT_PROTOCOL_LIBRARY_FILE}"
)
SUMMARY_PROMPT_VERSION = "baseline_summary.txt"
PROMPT_VERSION = f"{DECISION_PROMPT_VERSION}+{SUMMARY_PROMPT_VERSION}"
MAX_CORRECTION_QUESTIONS = 2
MAX_SUMMARY_GENERATION_ATTEMPTS = 3
OPENING_QUESTION = "Please tell me what health problem you have today."
OPENING_MESSAGE = (
    "Hello, I’m here to help collect some information before you speak with the "
    f"clinician. {OPENING_QUESTION}"
)


# 功能：加载当前使用的覆盖跟踪提示词，主诉参考由检索模块另行选择。
def load_decision_prompt() -> str:
    """Load universal rules; complaint guidance is retrieved separately."""
    return load_prompt(DECISION_PROMPT_FILE)


class SummaryGenerationError(RuntimeError):
    """Summary output remained invalid after the engine's own repair attempts."""

NEW_PATIENT_BACKGROUND_TOPICS = [
    "allergies and the reaction caused",
    "current medications and supplements",
    "important past or ongoing medical conditions",
    "previous hospitalizations, operations, or major procedures",
    "important family medical history",
]

DEVICE_CATALOG = {
    "blood_pressure_monitor": ["blood pressure", "pulse if supplied"],
    "pulse_oximeter": ["oxygen saturation", "pulse if supplied"],
    "thermometer": ["body temperature"],
    "stadiometer": ["height or length"],
    "weighing_scale": ["adult or infant weight"],
    "stethoscope": ["audio capture status or physician-documented auscultation finding"],
    "spirometer": ["spirometry measurement"],
    "otoscope": ["patient/caregiver capture status or physician-documented finding"],
}

# Runtime deployment assumption supplied by Jano: every device in the catalog is
# physically available for the current consultation. Procedures that should not
# be performed independently are completed with on-site trained-staff support.
DEVICE_WORKFLOW_CONTEXT = {
    "all_listed_devices_available_now": True,
    "trained_staff_available_now": True,
    "assisted_devices": {
        "stethoscope": "trained_staff",
        "spirometer": "trained_staff",
        "otoscope": "trained_staff",
    },
    "conditional_self_service_devices": {
        "otoscope": "patient_self_capture_only_when_device_workflow_and_safety_allow",
    },
    "media_handling": {
        "storage_owner": "backend_only",
        "raw_media_or_storage_reference_sent_to_intake_ai": False,
        "interpretation_owner": "physician_only",
        "intake_ai_receives_capture_status_only": True,
    },
    "physician_documented_findings_may_be_added_later": True,
    "patient_must_not_self_perform_assisted_procedures": True,
}


class BaselineAction(str, Enum):
    ASK = "ask"
    REQUEST_MEASUREMENT = "request_measurement"
    PRESENT_SUMMARY = "present_summary"
    ESCALATE = "escalate"


class CoveragePriority(str, Enum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"


class CoverageStatus(str, Enum):
    PENDING = "pending"
    KNOWN = "known"
    DENIED = "denied"
    PARTIAL = "partial"
    REFUSED = "refused"
    UNKNOWN = "unknown"
    CONFLICTING = "conflicting"
    NOT_APPLICABLE = "not_applicable"


class CoverageTarget(BaseModel):
    target_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    label: str
    priority: CoveragePriority
    status: CoverageStatus = CoverageStatus.PENDING
    value_summary: str | None = None
    source_turn_ids: list[str] = Field(default_factory=list)
    question_hint: str
    source: str = "universal_framework"
    activation_condition: str | None = None
    group_id: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_.-]*$")
    atom_key: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_.-]*$")
    inapplicable_due_to: str | None = None


class CoverageUpdate(BaseModel):
    target_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    status: CoverageStatus
    value_summary: str | None = None
    source_turn_ids: list[str] = Field(default_factory=list)


class NewCoverageTarget(BaseModel):
    target_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    label: str
    priority: CoveragePriority
    question_hint: str
    source: str = "model_dynamic"
    activation_condition: str | None = None
    group_id: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_.-]*$")
    atom_key: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_.-]*$")


# 功能：创建通用问诊覆盖目标，区分安全、重要及可选信息。
def _initial_coverage_state() -> dict[str, CoverageTarget]:
    """Stable generic information atoms; complaint-specific atoms come from the model.

    Each row represents one independently answerable information need. Related
    atoms may still be asked together, but their statuses are updated separately.
    """
    rows = [
        ("chief_concern", "Chief concern", "P1", "What health problem brought you in today?"),
        ("immediate_safety_screen", "Relevant immediate safety screen", "P0", "Are you having any severe or urgent symptoms right now?"),
        ("current_problem_onset", "Onset", "P1", "When did it start?"),
        ("current_problem_course", "Course since onset", "P1", "How has it changed since it started?"),
        ("current_problem_duration", "Duration", "P1", "How long does it last?"),
        ("current_problem_timing_pattern", "Timing or frequency pattern", "P1", "When or how often does it happen?"),
        ("current_problem_character", "Character or quality", "P1", "How would you describe what the main symptom feels like?"),
        ("current_problem_location_distribution", "Location or distribution when meaningful", "P1", "Where is the symptom, or is location not meaningful for this symptom?"),
        ("current_problem_severity", "Severity or intensity", "P1", "How severe is it?"),
        ("current_problem_functional_impact", "Functional impact", "P1", "What does it make harder or stop you doing?"),
        ("associated_symptom_screen", "Other symptoms occurring with the main problem", "P1", "What other symptoms have come with it?"),
        ("aggravating_factors", "Aggravating factors", "P1", "What makes it worse?"),
        ("relieving_factors", "Relieving factors", "P1", "What makes it better?"),
        ("previous_episodes", "Previous similar episodes", "P1", "Has this happened before?"),
        ("treatment_tried", "Treatment or self-care tried for this episode", "P1", "What have you tried for it this time?"),
        ("medication_reconciliation", "Current medicines", "P1", "What medicines or supplements do you currently take?"),
        ("allergies", "Reported allergies", "P1", "Do you have any allergies?"),
        ("allergy_reaction_details", "Reaction caused by a reported allergy", "P1", "What reaction does the allergy cause?"),
        ("relevant_medical_history", "Relevant medical history", "P1", "What relevant health conditions have you had?"),
        ("relevant_surgical_history", "Relevant surgical history", "P1", "Have you had any relevant operations or procedures?"),
        ("final_additional_concerns", "Additional concerns", "P1", "Is there anything else you want the clinician to know today?"),
        ("relevant_social_history", "Relevant social history", "P2", "Are there any relevant habits or social circumstances?"),
        ("relevant_exposure_history", "Relevant exposure history", "P2", "Have you had any relevant recent exposures?"),
        ("relevant_family_history", "Relevant family history", "P2", "Is there any relevant family medical history?"),
        ("reproductive_history", "Relevant reproductive history", "P2", "Is reproductive or pregnancy history relevant here?"),
    ]
    atom_keys = {
        "chief_concern": "consultation.chief_concern",
        "immediate_safety_screen": "safety.immediate_screen",
        "current_problem_onset": "primary_symptom.onset",
        "current_problem_course": "primary_symptom.course",
        "current_problem_duration": "primary_symptom.duration",
        "current_problem_timing_pattern": "primary_symptom.timing_pattern",
        "current_problem_character": "primary_symptom.character",
        "current_problem_location_distribution": "primary_symptom.location",
        "current_problem_severity": "primary_symptom.severity",
        "current_problem_functional_impact": "primary_symptom.functional_impact",
        "associated_symptom_screen": "primary_symptom.associated_symptom_screen",
        "aggravating_factors": "primary_symptom.aggravating_factors",
        "relieving_factors": "primary_symptom.relieving_factors",
        "previous_episodes": "primary_symptom.previous_episodes",
        "treatment_tried": "primary_symptom.treatment_tried",
        "medication_reconciliation": "history.medications",
        "allergies": "history.allergies",
        "allergy_reaction_details": "history.allergy_reaction_details",
        "relevant_medical_history": "history.medical",
        "relevant_surgical_history": "history.surgical",
        "final_additional_concerns": "consultation.additional_concerns",
        "relevant_social_history": "history.social",
        "relevant_exposure_history": "history.exposure",
        "relevant_family_history": "history.family",
        "reproductive_history": "history.reproductive",
    }
    return {
        target_id: CoverageTarget(
            target_id=target_id,
            label=label,
            priority=CoveragePriority(priority),
            question_hint=question_hint,
            group_id=atom_keys[target_id].rsplit(".", 1)[0],
            atom_key=atom_keys[target_id],
        )
        for target_id, label, priority, question_hint in rows
    }


GENERIC_COVERAGE_TARGET_IDS = frozenset(_initial_coverage_state())
GENERIC_TARGET_ATOM_KEYS = {
    target_id: target.atom_key for target_id, target in _initial_coverage_state().items()
}

# Default conversational order, not a clinical gate: targeted safety and newly
# significant disclosures can always take precedence. Values already known or
# genuinely inapplicable must not be asked again to satisfy this ordering.
PREFERRED_SYMPTOM_TARGET_ORDER = (
    "current_problem_character", "current_problem_location_distribution",
    "current_problem_severity", "current_problem_functional_impact",
    "current_problem_onset", "current_problem_duration",
    "current_problem_course", "current_problem_timing_pattern",
    "relieving_factors", "aggravating_factors", "associated_symptom_screen",
)
ROUTINE_CHECKUP_HISTORY_TARGETS = (
    "relevant_medical_history", "relevant_surgical_history",
    "medication_reconciliation", "allergies", "reproductive_history",
    "relevant_social_history", "relevant_family_history",
)


class SessionPhase(str, Enum):
    INTERVIEW = "interview"
    CORRECTION = "correction"
    CONFIRMATION = "confirmation"
    COMPLETED = "completed"
    ESCALATED = "escalated"


class BaselineFactStatus(str, Enum):
    DENIED = "denied"
    REPORTED = "reported"
    RECORD_SUPPLIED = "record_supplied"
    MEASURED = "measured"
    UNCERTAIN = "uncertain"
    CONFLICTING = "conflicting"


class MedicalDevice(str, Enum):
    BLOOD_PRESSURE_MONITOR = "blood_pressure_monitor"
    PULSE_OXIMETER = "pulse_oximeter"
    THERMOMETER = "thermometer"
    STADIOMETER = "stadiometer"
    WEIGHING_SCALE = "weighing_scale"
    STETHOSCOPE = "stethoscope"
    SPIROMETER = "spirometer"
    OTOSCOPE = "otoscope"


class DeviceMeasurementRequest(BaseModel):
    device: MedicalDevice
    requested_measurement: str
    patient_instruction: str


class DeviceMeasurementInput(BaseModel):
    device: MedicalDevice
    measurements: dict[str, str | int | float | bool]
    measured_at: str | None = None
    quality_status: str | None = None


class BaselineSummaryFact(BaseModel):
    display_id: str | None = Field(default=None,
        description='Unique local fact key such as F1, F2. Copy this exact key into display_groups.fact_keys; not an API fact ID.')
    supersedes_fact_id: str | None = None
    corrects_source_turn_ids: list[str] = Field(default_factory=list,
        description='For an actual patient correction only: original evidence turn IDs whose value is corrected. Empty for additions and restatements.')
    corrects_profile_field: Literal['age', 'sex', 'pregnancy_status'] | None = Field(default=None,
        description='Only for an explicit patient correction to registration, not a missing or inferred demographic.')
    corrected_profile_value: str | None = Field(default=None,
        description='Corrected age as digits, sex F/M/other/not_provided, or pregnancy_status pregnant/not_pregnant/not_applicable/prefer_not_to_say. Must be supported by this fact patient source.')
    category: str = Field(description=(
        'Use the clinical meaning of this atom. Current functional ability or '
        'oral-fluid tolerance belongs in HPI, not social/diet history. '
        'Explicitly absent current symptoms belong in pertinent_negatives.'))
    statement: str
    source_turn_ids: list[str] = Field(default_factory=list)
    status: BaselineFactStatus = Field(description=(
        'reported/denied for patient evidence; record_supplied for record-only '
        'facts; measured for actual returned measurements; uncertain for an '
        'unknown detail. Conflicting means incompatible claims about the same '
        'clinical detail and time, NOT an explicitly outdated/superseded entry '
        'or an ordinary change in treatment. Prescription alone is not use.'))
    display_role: Literal['clinical_fact', 'routine_gap', 'important_gap', 'safety_gap'] = Field(
        default='clinical_fact',
        description='Presentation only: classify a pure uncertain/refused information gap; never hide a substantive fact or conflict.')
    patient_text: str | None = Field(default=None,
        description='Short plain-English second-person rendering of this same fact only; preserve quantities, timing, negation and uncertainty. No extra claims. May be null for a pure ordinary gap hidden from patient confirmation.')
    patient_merge_key: str | None = Field(default=None, description=(
        'Display-only semantic thread, not clinical evidence. Outside Symptoms, '
        'share a key only for the same specific event, condition, medicine/regimen, '
        'allergen/reaction, habit, family subject or reproductive event. '
        'Separate previous episodes, baseline conditions and surgery; separate '
        'regular medicines from treatment of the current complaint. '
        'Never use the whole heading/category as a key. Null means do not merge '
        'this fact with other non-Symptoms facts. Never display the key.'))
    history_element: Literal['onset', 'course', 'location', 'character', 'severity',
        'impact', 'associated_symptoms', 'aggravating', 'relieving', 'intervention'] | None = Field(
        default=None, description='Current-illness HPI element only; null for unrelated history. Does not change evidence status.')

    # 功能：去重并清理事实来源编号，保留可机读的稳定引用。
    @model_validator(mode="after")
    def normalize_source_turn_ids(self) -> "BaselineSummaryFact":
        # Keep source references machine-readable and stable. Record-supplied
        # facts may have no P/M turn because they originate in patient_context;
        # every other fact is checked against the saved transcript later.
        self.source_turn_ids = list(
            dict.fromkeys(
                str(source_id).strip()
                for source_id in self.source_turn_ids
                if str(source_id).strip()
            )
        )
        return self


class PhysicianSummarySection(BaseModel):
    heading: str = Field(min_length=1)
    points: list[str] = Field(min_length=1)


class SummaryDisplayGroup(BaseModel):
    audience: Literal['patient', 'physician']
    category: str = Field(description='A referenced subjective fact category. Every physician group stays within exactly one category; keep chief complaint, HPI, pertinent negatives and medications separate.')
    text: str = Field(min_length=1, description=(
        'Concise semantic merge of all referenced facts, preserving every unique detail; no extra claims. '
        'For physician HPI only, its first sentence identifies the primary presenting symptom '
        'and its supported onset before associated symptoms or counts. Never invent onset.'))
    fact_keys: list[str] = Field(min_length=1, description='Exact display_id values from THIS response facts list; copy keys, do not count list positions. Include repeated recaps.')


class BaselineClinicianSummary(BaseModel):
    patient_summary_points: list[str] = Field(
        min_length=1,
        description=(
            "Complete non-repetitive factual points for the patient to verify. "
            "Do not omit material information merely to make the list shorter."
        )
    )
    chief_concern: str
    concise_narrative: str = Field(description=(
        'Factual physician HPI: first sentence identifies the primary presenting symptom '
        'and its supported onset, before secondary symptoms or frequency counts. '
        'Preserve uncertain timing; never invent an onset for an unknown or symptom-free visit.'))
    physician_summary_sections: list[PhysicianSummarySection] = Field(
        min_length=1,
        description=(
            "Factual physician handoff sections with atomic bullet points. Include all "
            "material facts without diagnosis, inference, assessment, or advice."
        )
    )
    facts: list[BaselineSummaryFact] = Field(default_factory=list)
    display_groups: list[SummaryDisplayGroup] = Field(default_factory=list,
        description='Same-call, audience-specific semantic merges linked to facts; raw facts and sources are never deleted.')
    unresolved_information: list[str] = Field(default_factory=list)
    routine_information_gaps: list[str] = Field(default_factory=list,
        description='Exact copies of ordinary unresolved_information items to omit from visible summaries only; retain the originals.')
    safety_flags: list[str] = Field(default_factory=list)

    # 功能：移除总结条目前多余的项目符号和空白。
    @staticmethod
    def _clean_point(value: str) -> str:
        return re.sub(r"^[\s\-•*>]+", "", value).strip()

    # 功能：清理空白条目并确保患者总结含有可见文本。
    @model_validator(mode="after")
    def require_visible_patient_summary(self) -> "BaselineClinicianSummary":
        cleaned = [
            self._clean_point(point)
            for point in self.patient_summary_points
            if self._clean_point(point)
        ]
        if not cleaned:
            raise ValueError("Patient-facing summary must contain visible factual text.")
        self.patient_summary_points = cleaned
        return self

    # 功能：把患者核对条目渲染为可展示的英文总结文本。
    @computed_field(return_type=str)
    @property
    def patient_facing_summary(self) -> str:
        from .summary_presentation import split_patient_topic
        lines, previous_topic = [], None
        for point in self.patient_summary_points:
            topic, text = split_patient_topic(self._clean_point(point))
            if not text:
                continue
            if topic and topic != previous_topic:
                if lines:
                    lines.append('')
                lines.extend([topic + ':', ''])
            lines.append('- ' + text)
            previous_topic = topic
        return '\n'.join(lines)

    # 功能：按医生总结段落拼接临床交接文本。
    @computed_field(return_type=str)
    @property
    def physician_case_summary(self) -> str:
        blocks: list[str] = []
        for section in self.physician_summary_sections:
            heading = section.heading.strip().rstrip(":")
            points = [
                f"- {self._clean_point(point)}"
                for point in section.points
                if self._clean_point(point)
            ]
            if heading and points:
                blocks.append(f"{heading}:\n" + "\n".join(points))
        return "\n\n".join(blocks)


class BaselineModelDecision(BaseModel):
    action: BaselineAction
    acknowledgement: str | None = None
    next_question: str | None = None
    device_request: DeviceMeasurementRequest | None = None
    review_required: bool = False
    safety_flags: list[str] = Field(default_factory=list)
    generation_warnings: list[str] = Field(default_factory=list)
    coverage_updates: list[CoverageUpdate] = Field(default_factory=list)
    new_coverage_targets: list[NewCoverageTarget] = Field(default_factory=list)
    next_target_id: str | None = None
    asked_target_ids: list[str] = Field(default_factory=list, description=(
        'ALL independent information targets actually asked in next_question, '
        'including secondary clauses. Normally at most two separately answerable '
        'details, not two bundles. Reuse existing atomic keys; do not hide '
        'severity plus functional impact or onset plus course in a new atom.'))
    state_summary: str | None = None
    background_completeness_audit_completed: bool = False
    final_concerns_response: Literal[
        'no_additional_concerns', 'additional_information', 'new_concern',
        'uncertain', 'refused'
    ] | None = Field(default=None, description=(
        'Classify the latest patient reply only when it answers the actual '
        'final additional-concerns question. Distinguish explicit closure from '
        'supplementary history/new requests and uncertainty. Null otherwise. '
        'This is not patient confirmation of the later factual summary.'))
    symptom_assessment_applicable: bool | None = Field(
        default=None,
        description="Set true on ordinary decisions while an actual active symptom needs CLITAA/OLDCARTS assessment. False for a symptom-free preventive/refill visit, not a denial of safety symptoms. Reassess if a symptom is disclosed."
    )

    # 功能：校验模型选择的动作必须包含对应问题或设备请求，移除不适用字段。
    @model_validator(mode="after")
    def validate_action_payload(self) -> "BaselineModelDecision":
        if self.action == BaselineAction.ASK:
            if not self.next_question or not self.next_question.strip():
                raise ValueError("An ask decision requires next_question.")
            self.device_request = None
            if not self.asked_target_ids and self.next_target_id:
                self.asked_target_ids = [self.next_target_id]
        if self.action == BaselineAction.REQUEST_MEASUREMENT:
            if not self.acknowledgement or not self.acknowledgement.strip():
                raise ValueError("A request_measurement decision requires acknowledgement.")
            if self.device_request is None:
                raise ValueError("A request_measurement decision requires device_request.")
            self.next_question = None
            if not self.asked_target_ids and self.next_target_id:
                self.asked_target_ids = [self.next_target_id]
        if self.action == BaselineAction.PRESENT_SUMMARY:
            self.acknowledgement = None
            self.next_question = None
            self.device_request = None
            self.asked_target_ids = []
        if self.action == BaselineAction.ESCALATE:
            self.acknowledgement = None
            self.next_question = None
            self.device_request = None
            self.asked_target_ids = []
            self.review_required = True
            if not self.safety_flags:
                raise ValueError("An escalate decision requires at least one safety flag.")
        if self.safety_flags:
            self.review_required = True
        return self


class BaselineSummaryWireSchema(BaselineClinicianSummary):
    """Flat provider-facing schema; converted locally to the nested API model."""

    review_required: bool = False


class BaselineSummaryOutput(BaseModel):
    clinician_summary: BaselineClinicianSummary
    review_required: bool = False
    safety_flags: list[str] = Field(default_factory=list)
    fallback_used: bool = False
    generation_warnings: list[str] = Field(default_factory=list)

    # 功能：生成供应商可接受的总结结构模式，兼容内部包装与模型端扁平字段。
    @classmethod
    def __get_pydantic_json_schema__(cls, core_schema: Any, handler: Any) -> Any:
        # Several OpenAI-compatible providers repeatedly ignore the single
        # ``clinician_summary`` nesting layer. Ask providers for the naturally
        # flat clinical payload they already produce; the before-validator
        # below wraps it into our stable public/runtime representation.
        return handler(BaselineSummaryWireSchema.__pydantic_core_schema__)

    # 功能：兼容供应商返回的扁平总结结构，恢复内部统一包装。
    @model_validator(mode="before")
    @classmethod
    def wrap_flat_clinician_summary(cls, value: Any) -> Any:
        """Repair a common compatible-API shape without another model call.

        Some providers follow the inner clinician-summary schema but omit the
        required outer ``clinician_summary`` key. This transformation changes
        only JSON structure; it never invents or rewrites clinical content.
        """
        if not isinstance(value, dict) or "clinician_summary" in value:
            return value
        if "patient_summary_points" not in value:
            return value

        # Compatible providers sometimes flatten the inner object and rename
        # ``physician_summary_sections`` to ``physician_summary``. Preserve all
        # text verbatim while converting only the surrounding JSON shape.
        section_source = value.get("physician_summary_sections")
        if section_source is None:
            for alias in (
                "physician_summary",
                "physician_case_summary",
                "physician_handoff",
                "doctor_summary",
            ):
                if value.get(alias) is not None:
                    section_source = value[alias]
                    break
        value = dict(value)
        normalized_sections = cls._normalize_physician_sections(section_source)
        if normalized_sections is not None:
            value["physician_summary_sections"] = normalized_sections
            if not value.get("chief_concern"):
                chief_points = cls._points_for_section(
                    normalized_sections, "subjective - chief concern"
                )
                if chief_points:
                    value["chief_concern"] = chief_points[0]
            if not value.get("concise_narrative"):
                hpi_points = cls._points_for_section(
                    normalized_sections,
                    "subjective - history of present illness",
                )
                if hpi_points:
                    value["concise_narrative"] = " ".join(hpi_points)
        inner_keys = set(BaselineClinicianSummary.model_fields)
        clinician_summary = {
            key: item for key, item in value.items() if key in inner_keys
        }
        outer = {
            key: item
            for key, item in value.items()
            if key not in inner_keys or key in {"safety_flags"}
        }
        outer["clinician_summary"] = clinician_summary
        return outer

    # 功能：兼容不同医生总结字段形式，统一为有标题的段落列表。
    @staticmethod
    def _normalize_physician_sections(value: Any) -> list[dict[str, Any]] | None:
        if isinstance(value, dict) and isinstance(value.get("sections"), list):
            value = value["sections"]
        if isinstance(value, dict):
            sections: list[dict[str, Any]] = []
            for heading, content in value.items():
                points = BaselineSummaryOutput._coerce_section_points(content)
                if points:
                    sections.append({"heading": str(heading), "points": points})
            return sections or None
        if not isinstance(value, list):
            return None
        sections = []
        for item in value:
            if not isinstance(item, dict):
                return None
            heading = (
                item.get("heading")
                or item.get("title")
                or item.get("name")
                or item.get("section")
            )
            points = BaselineSummaryOutput._coerce_section_points(item)
            if not heading or not points:
                return None
            sections.append({"heading": heading, "points": points})
        return sections or None

    # 功能：把兼容格式的医生总结段落转换为统一条目列表。
    @staticmethod
    def _coerce_section_points(value: Any) -> list[str]:
        """Extract existing section text from compatible JSON shapes."""
        if isinstance(value, str):
            return [value] if value.strip() else []
        if isinstance(value, list):
            points: list[str] = []
            for item in value:
                if isinstance(item, str) and item.strip():
                    points.append(item)
                elif isinstance(item, dict):
                    text = (
                        item.get("statement")
                        or item.get("text")
                        or item.get("content")
                        or item.get("summary")
                    )
                    if isinstance(text, str) and text.strip():
                        points.append(text)
            return points
        if not isinstance(value, dict):
            return []
        for key in (
            "points",
            "bullets",
            "content",
            "summary",
            "text",
            "details",
            "facts",
            "statements",
        ):
            if key in value:
                points = BaselineSummaryOutput._coerce_section_points(value[key])
                if points:
                    return points
        return []

    # 功能：从兼容结构中抽取指定医生总结段落的文本条目。
    @staticmethod
    def _points_for_section(
        sections: list[dict[str, Any]], heading: str
    ) -> list[str]:
        target = heading.strip().rstrip(":").casefold()
        for section in sections:
            section_heading = str(section.get("heading") or "").strip().rstrip(":")
            if section_heading.casefold() != target:
                continue
            return [
                str(point).strip()
                for point in section.get("points") or []
                if str(point).strip()
            ]
        return []

    # 功能：根据总结和风险提示统一人工核对标记。
    @model_validator(mode="after")
    def align_review_flag(self) -> "BaselineSummaryOutput":
        if self.safety_flags or self.clinician_summary.safety_flags:
            self.review_required = True
        return self


class BaselineTurnResult(BaseModel):
    session_id: str
    status: str
    patient_message: str
    next_question: str | None = None
    device_request: DeviceMeasurementRequest | None = None
    patient_summary: str | None = None
    clinician_summary: BaselineClinicianSummary | None = None
    patient_confirmation_required: bool = False
    patient_confirmed: bool = False
    summary_trigger: str | None = None
    summary_fallback_used: bool = False
    summary_generation_warnings: list[str] = Field(default_factory=list)
    review_required: bool = False
    safety_flags: list[str] = Field(default_factory=list)
    patient_turn_count: int
    measurement_turn_count: int = 0
    correction_questions_asked: int = 0
    is_new_patient: bool = False
    model: str
    prompt_version: str = PROMPT_VERSION
    response_latency_ms: float = Field(
        default=0.0,
        ge=0,
        description=(
            "Server-side elapsed time from receiving this turn to producing the "
            "next question, measurement request, summary, or closing response."
        ),
    )
    time_to_first_visible_ms: float | None = Field(
        default=None,
        ge=0,
        description="Elapsed time until the first patient-visible model character.",
    )
    time_to_complete_visible_ms: float | None = Field(
        default=None,
        ge=0,
        description="Elapsed time until the complete patient-visible message exists.",
    )
    structured_completion_latency_ms: float | None = Field(
        default=None,
        ge=0,
        description="Elapsed time until the full structured output is parsed and validated.",
    )
    model_calls: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Per-call model and actual upstream provider metadata.",
    )
    interview_mode: str = "legacy"
    coverage_state: list[CoverageTarget] = Field(default_factory=list)
    coverage_blockers: list[str] = Field(default_factory=list)
    active_complaint_protocol_ids: list[str] = Field(default_factory=list)


@dataclass
class BaselineSession:
    patient_context: dict[str, Any] = field(default_factory=dict)
    transcript: list[dict[str, Any]] = field(default_factory=list)
    is_new_patient: bool = False
    patient_turn_count: int = 0
    measurement_turn_count: int = 0
    phase: SessionPhase = SessionPhase.INTERVIEW
    correction_questions_asked: int = 0
    current_summary: BaselineClinicianSummary | None = None
    summary_trigger: str | None = None
    summary_fallback_used: bool = False
    summary_generation_warnings: list[str] = field(default_factory=list)
    review_required: bool = False
    safety_flags: list[str] = field(default_factory=list)
    measurement_abnormal_counts: dict[str, int] = field(default_factory=dict)
    coverage_state: dict[str, CoverageTarget] = field(default_factory=dict)
    coverage_tracking_active: bool = False
    last_question_target_id: str | None = None
    coverage_question_attempts: dict[str, int] = field(default_factory=dict)
    coverage_atom_attempts: dict[str, int] = field(default_factory=dict)
    locked_coverage_targets: set[str] = field(default_factory=set)
    locked_coverage_atoms: set[str] = field(default_factory=set)
    coverage_audit_log: list[dict[str, Any]] = field(default_factory=list)
    active_complaint_protocol_ids: list[str] = field(default_factory=list)
    background_completeness_audit_completed: bool = False
    lock: Lock = field(default_factory=Lock)


class BaselineInterviewEngine:
    """Model-driven interview with structured decisions and factual summaries."""

    # 功能：加载覆盖跟踪提示词、主诉参考和总结指令，准备原问诊模型引擎。
    def __init__(self, llm: LLMClient, settings: Settings | None = None):
        self.llm = llm
        self.device_catalog = DEVICE_CATALOG
        self.settings = settings or get_settings()
        # Keep decision and summary instructions separate. The decision prompt is
        # sent on every turn, while the larger summary-format instructions are
        # needed only at handoff.
        self.decision_prompt_version = DECISION_PROMPT_VERSION
        self.system_prompt = load_decision_prompt()
        self.complaint_protocol_library = load_prompt(
            COMPLAINT_PROTOCOL_LIBRARY_FILE
        )
        self.summary_prompt = (load_prompt(SUMMARY_PROMPT_VERSION) + "\n\n"
                               + load_prompt("physician_hpi_opening.txt"))
        self.red_flag_engine = RedFlagEngine(enabled=self.settings.enable_local_text_rules)
        self.summary_start_observer: Callable[[], None] | None = None

    # 功能：设置总结开始时的进度回调，不把界面状态写成患者事实。
    def set_summary_start_observer(
        self, observer: Callable[[], None] | None
    ) -> None:
        """Register an optional UI progress callback; it is not transcript data."""
        self.summary_start_observer = observer

    # 功能：把结构化校验失败转成下一次模型重生成指令，避免回显原始敏感输入。
    @staticmethod
    def _structured_output_repair(
        exc: ValidationError, response_model: type[BaseModel]
    ) -> dict[str, Any]:
        errors = []
        provided_top_level_fields: set[str] = set()
        for item in exc.errors(include_input=False, include_url=False):
            errors.append(
                {
                    "location": ".".join(str(part) for part in item.get("loc", ()))
                    or "root",
                    "message": item.get("msg", "Invalid structured output."),
                    "type": item.get("type", "validation_error"),
                }
            )
        for item in exc.errors(include_input=True, include_url=False):
            invalid_input = item.get("input")
            if isinstance(invalid_input, dict):
                provided_top_level_fields.update(str(key) for key in invalid_input)
        return {
            "required_action": "regenerate_complete_replacement_object",
            "response_schema": response_model.__name__,
            "previous_output_was_rejected": True,
            "validation_errors": errors,
            "provided_top_level_fields": sorted(provided_top_level_fields),
            "instruction": (
                "Return a complete replacement object that satisfies every field and "
                "cross-field requirement. Do not explain the error and do not return "
                "the rejected object."
            ),
        }

    # 功能：检查总结可见格式及证据引用，返回需要修复的具体问题。
    @staticmethod
    def _summary_quality_issues(
        output: BaselineSummaryOutput, session: BaselineSession
    ) -> list[str]:
        summary = output.clinician_summary
        issues: list[str] = []
        points = [point.strip() for point in summary.patient_summary_points if point.strip()]
        if not points:
            issues.append(
                "patient_summary_points must contain visible factual text"
            )
        forbidden_fragments = (
            "chief_concern",
            "patient_summary_points",
            "physician_summary_sections",
            "clinician_summary",
            "source_turn_ids",
        )
        for index, point in enumerate(points, start=1):
            lowered = point.lower()
            if any(fragment in lowered for fragment in forbidden_fragments):
                issues.append(
                    f"patient_summary_points[{index}] contains an internal JSON field name"
                )
            pronoun_text = re.sub(r"^[^A-Za-z]+", "", point)
            if re.match(r"(?i)^(i|i'm|i’ve|i've|my|me|we|our)\b", pronoun_text):
                issues.append(
                    f"patient_summary_points[{index}] uses first person; address the patient as 'You'"
                )
            if len(point.split()) > 60:
                issues.append(
                    f"patient_summary_points[{index}] is too long and must be split"
                )

        allowed_headings = [
            "Consultation context",
            "Subjective - Chief concern",
            "Subjective - History of present illness",
            "Subjective - Pertinent positives",
            "Subjective - Pertinent negatives",
            "Subjective - Relevant history",
            "Subjective - Medications",
            "Subjective - Allergies",
            "Subjective - Reproductive/OB history",
            "Subjective - Social/exposure history",
            "Subjective - Family history",
            "Objective",
            "Safety and handoff",
        ]
        headings = [section.heading.strip() for section in summary.physician_summary_sections]
        invalid = [heading for heading in headings if heading not in allowed_headings]
        if invalid:
            issues.append(f"physician summary has invalid headings: {invalid}")
        if len(headings) != len(set(headings)):
            issues.append("physician summary contains duplicate headings")
        positions = [allowed_headings.index(heading) for heading in headings if heading in allowed_headings]
        if positions != sorted(positions):
            issues.append("physician summary headings are not in the required order")
        required_headings = {
            "Consultation context",
            "Subjective - Chief concern",
            "Subjective - History of present illness",
            "Safety and handoff",
        }
        if any(turn.get("speaker") == "device" for turn in session.transcript):
            required_headings.add("Objective")
        missing = sorted(required_headings - set(headings))
        if missing:
            issues.append(f"physician summary is missing required sections: {missing}")
        physician_points = [
            point.strip()
            for section in summary.physician_summary_sections
            for point in section.points
            if point.strip()
        ]
        if not physician_points:
            issues.append("physician summary must contain visible factual text")
        for index, point in enumerate(physician_points, start=1):
            if any(fragment in point.lower() for fragment in forbidden_fragments):
                issues.append(
                    f"physician summary bullet {index} contains an internal JSON field name"
                )

        visible_summary_texts = [
            summary.chief_concern,
            summary.concise_narrative,
            *points,
            *physician_points,
            *summary.unresolved_information,
            *summary.safety_flags,
        ]
        for index, text in enumerate(visible_summary_texts, start=1):
            if re.search(r"(?i)(?<![A-Za-z0-9])[PM]\d+(?![A-Za-z0-9])", text):
                issues.append(
                    f"visible summary text {index} exposes an internal P/M source ID"
                )

        transcript_source_ids = {
            str(turn.get("turn_id") or "").strip()
            for turn in session.transcript
            if turn.get("speaker") in {"patient", "device"}
            and str(turn.get("turn_id") or "").strip()
        }
        transcript_source_ids.update(str(item['turn_id']) for item in session.patient_context.get('api_record_evidence', []))
        if not summary.facts:
            issues.append(
                "facts must contain structured factual claims with traceable sources"
            )
        for index, fact in enumerate(summary.facts, start=1):
            if (
                fact.status != BaselineFactStatus.RECORD_SUPPLIED
                and not fact.source_turn_ids
            ):
                issues.append(
                    "provenance: "
                    f"facts[{index}] must reference at least one patient or measurement turn"
                )
            invalid_sources = sorted(
                source_id
                for source_id in fact.source_turn_ids
                if source_id not in transcript_source_ids
            )
            if invalid_sources:
                issues.append(
                    "provenance: "
                    f"facts[{index}] references source IDs absent from transcript: "
                    f"{invalid_sources}"
                )
            if fact.supersedes_fact_id and 'previous_api_facts' in session.patient_context:
                old = next((item for item in session.patient_context['previous_api_facts']
                            if item.get('fact_id') == fact.supersedes_fact_id), None)
                correction_ids = {str(turn.get('turn_id')) for turn in session.transcript
                                  if turn.get('speaker') == 'patient'
                                  and str(turn.get('turn_id', '')).startswith('C')}
                if (old is None or old.get('field_path') != 'subjective.' + fact.category
                        or not correction_ids.intersection(fact.source_turn_ids)):
                    issues.append(
                        f"replacement: facts[{index}] has an invalid supersedes_fact_id. "
                        "Use null for unchanged/restated facts; only an actual patient correction "
                        "may replace an existing fact in the same category. Preserve the supported fact."
                    )
        return issues

    # 功能：保留原总结的同时清除无法追溯的引用，明确标记需要人工核对。
    @staticmethod
    def _degrade_unresolved_provenance(
        output: BaselineSummaryOutput, session: BaselineSession
    ) -> BaselineSummaryOutput:
        """Keep a valid summary while removing source IDs that cannot be traced.

        This is used only after the model has already been asked repeatedly to
        re-check the fact against the transcript. An empty source list means
        provenance is unresolved; it must never be interpreted as verified.
        """
        degraded = output.model_copy(deep=True)
        valid_source_ids = {
            str(turn.get("turn_id") or "").strip()
            for turn in session.transcript
            if turn.get("speaker") in {"patient", "device"}
            and str(turn.get("turn_id") or "").strip()
        }
        valid_source_ids.update(str(item['turn_id']) for item in session.patient_context.get('api_record_evidence', []))
        affected = 0
        for fact in degraded.clinician_summary.facts:
            retained = [
                source_id
                for source_id in fact.source_turn_ids
                if source_id in valid_source_ids
            ]
            if retained != fact.source_turn_ids or (
                fact.status != BaselineFactStatus.RECORD_SUPPLIED and not retained
            ):
                affected += 1
            fact.source_turn_ids = retained
        degraded.review_required = True
        degraded.generation_warnings.append(
            "Structured fact provenance remained unresolved after repeated transcript "
            f"checks; untraceable source IDs were cleared for {affected} fact(s)."
        )
        return degraded

    # 功能：从展示文本清除内部证据编号，结构化来源字段仍单独保留。
    @staticmethod
    def _strip_visible_source_ids(text: str) -> str:
        """Remove internal P/M citations from human-readable summary text only."""
        cleaned = str(text or "")
        # Hide explicitly labelled acquisition citations, not arbitrary U-like
        # medical terms. The source identity remains in the structured facts.
        cleaned = re.sub(r'\b((?:system|acquisition|measurement) record|source)\s+U\d+\b',
                         r'\1',cleaned,flags=re.IGNORECASE)
        # Remove citation-only parentheses such as (P2), (P2, P5), or (M1; P3).
        cleaned = re.sub(
            r"\s*\((?:\s*[PM]\d+\s*[,;/&+]?\s*)+\)",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )
        # Also remove leaked standalone IDs while preserving normal words.
        cleaned = re.sub(
            r"(?i)(?<![A-Za-z0-9])[PM]\d+(?![A-Za-z0-9])",
            "",
            cleaned,
        )
        cleaned = re.sub(r"\s+([,.;:])", r"\1", cleaned)
        cleaned = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", cleaned)
        return re.sub(r"\s{2,}", " ", cleaned).strip()

    # 功能：清理患者可见总结中的内部字段名，保持原有临床文本含义。
    @staticmethod
    def _clean_internal_summary_labels(text: str) -> str:
        """Remove provider-leaked wire-field labels without changing clinical text."""
        replacements = {
            "chief_concern": "Chief concern",
            "patient_summary_points": "Patient summary",
            "physician_summary_sections": "Physician summary",
            "clinician_summary": "Clinical summary",
            "source_turn_ids": "Source turns",
        }
        cleaned = text.strip()
        for wire_name, visible_name in replacements.items():
            cleaned = re.sub(
                rf"(?i)\b{re.escape(wire_name)}\b",
                visible_name,
                cleaned,
            )
        return cleaned.strip(" \t\r\n,\"")

    @staticmethod
    def _is_summary_confirmation_claim(text: str) -> bool:
        """Confirmation is application state, never a pre-confirmation fact."""
        normalized = " ".join(str(text).lower().split())
        return bool(
            re.search(
                r"\b(?:summary|information recorded|collected information)\b"
                r".{0,80}\b(?:confirm|confirmed|confirmation|declin|reviewed)\b",
                normalized,
            )
            or re.search(
                r"\b(?:confirm|confirmed|confirmation|declin)\b"
                r".{0,80}\b(?:summary|information recorded|collected information)\b",
                normalized,
            )
        )

    @staticmethod
    def _device_measurement_statement(turn: dict[str, Any]) -> str:
        """Render one device turn as a factual, unit-aware summary statement."""
        values = turn.get("measurements") or {}
        parts: list[str] = []
        systolic = values.get("systolic_bp", values.get("bp_systolic"))
        diastolic = values.get("diastolic_bp", values.get("bp_diastolic"))
        if systolic is not None and diastolic is not None:
            parts.append(f"blood pressure {systolic}/{diastolic} mmHg")
        labels = {
            "spo2": ("oxygen saturation", "%"),
            "oxygen_saturation": ("oxygen saturation", "%"),
            "heart_rate": ("pulse", "beats/min"),
            "pulse_rate": ("pulse", "beats/min"),
            "pulse": ("pulse", "beats/min"),
            "temperature_c": ("temperature", "°C"),
            "height_cm": ("height", "cm"),
            "weight_kg": ("weight", "kg"),
        }
        skipped = {"systolic_bp", "bp_systolic", "diastolic_bp", "bp_diastolic"}
        for metric, value in values.items():
            if metric in skipped:
                continue
            label, unit = labels.get(metric, (str(metric).replace("_", " "), ""))
            parts.append(f"{label} {value}{unit if unit == '%' else (' ' + unit if unit else '')}")
        device = str(turn.get("device") or "device").replace("_", " ")
        return "; ".join(parts) if parts else f"{device}: no numeric value recorded"

    @staticmethod
    def _missing_visible_measurements(text: str, turn: dict[str, Any]) -> dict[str, Any]:
        # Formatting 99 as 99.0 is not a new measurement. Match the metric as
        # well as its value: a pulse of 99 must not hide a missing SpO2 of 99.
        normalized = text.casefold().replace("₂", "2").replace("_", " ")
        aliases = {
            "spo2": r"(?:spo2|oxygen(?: saturation| level)?)",
            "oxygen_saturation": r"(?:spo2|oxygen(?: saturation| level)?)",
            "pulse": r"(?:pulse|heart rate)", "pulse_rate": r"(?:pulse|heart rate)",
            "heart_rate": r"(?:pulse|heart rate)",
            "temperature_c": r"(?:temperature|temp)",
            "height_cm": r"height", "weight_kg": r"weight",
        }
        values = turn.get("measurements") or {}
        missing = {}
        for metric, value in values.items():
            try:
                number = format(float(value), "g")
                number_pattern = re.escape(number) + (r"(?:\.0+)?" if "." not in number else "")
            except (TypeError, ValueError):
                number_pattern = re.escape(str(value).casefold())
            number_pattern = r"(?<![\d.])" + number_pattern + r"(?![\d.])"
            if metric in {"systolic_bp", "bp_systolic", "diastolic_bp", "bp_diastolic"}:
                label = r"(?:blood pressure|bp|systolic|diastolic)"
            else:
                label = aliases.get(metric, re.escape(metric.replace("_", " ")))
            if not re.search(label + r"[^;\n]{0,45}?" + number_pattern, normalized):
                missing[metric] = value
        return missing

    @classmethod
    def _measurement_values_are_visible(cls, text: str, turn: dict[str, Any]) -> bool:
        return bool(turn.get("measurements")) and not cls._missing_visible_measurements(text, turn)

    # 功能：仅修复总结格式和展示缺陷，不改变患者原始临床事实。
    @classmethod
    def _repair_summary_quality_locally(
        cls, output: BaselineSummaryOutput, session: BaselineSession
    ) -> BaselineSummaryOutput:
        """Normalize presentation-only defects while preserving clinical content."""
        repaired = output.model_copy(deep=True)
        summary = repaired.clinician_summary
        changed = False

        patient_points: list[str] = []
        for original in summary.patient_summary_points:
            point = cls._strip_visible_source_ids(
                cls._clean_internal_summary_labels(original)
            )
            if not point:
                continue
            if cls._is_summary_confirmation_claim(point):
                changed = True
                continue
            if re.match(r"(?i)^(i|i'm|i’ve|i've|my|me|we|our)\b", point):
                point = f'You reported: "{point}"'
            chunks = [
                " ".join(point.split()[start : start + 60])
                for start in range(0, len(point.split()), 60)
            ]
            if point.startswith("Your recorded measurements were: "):
                chunks = [point]
            patient_points.extend(chunk for chunk in chunks if chunk)
            changed = changed or chunks != [original]
        summary.patient_summary_points = patient_points
        summary.chief_concern = cls._strip_visible_source_ids(
            cls._clean_internal_summary_labels(summary.chief_concern)
        )
        summary.concise_narrative = cls._strip_visible_source_ids(
            cls._clean_internal_summary_labels(summary.concise_narrative)
        )
        summary.unresolved_information = [
            cleaned
            for item in summary.unresolved_information
            if (cleaned := cls._strip_visible_source_ids(item))
            and not cls._is_summary_confirmation_claim(cleaned)
        ]
        summary.safety_flags = [
            cleaned
            for item in summary.safety_flags
            if (cleaned := cls._strip_visible_source_ids(item))
        ]

        heading_aliases = {
            "context": "Consultation context",
            "consultation context": "Consultation context",
            "chief concern": "Subjective - Chief concern",
            "chief complaint": "Subjective - Chief concern",
            "subjective - chief concern": "Subjective - Chief concern",
            "hpi": "Subjective - History of present illness",
            "history of present illness": "Subjective - History of present illness",
            "subjective - history of present illness": "Subjective - History of present illness",
            "pertinent positives": "Subjective - Pertinent positives",
            "pertinent negatives": "Subjective - Pertinent negatives",
            "relevant history": "Subjective - Relevant history",
            "medications": "Subjective - Medications",
            "allergies": "Subjective - Allergies",
            "reproductive/ob history": "Subjective - Reproductive/OB history",
            "social/exposure history": "Subjective - Social/exposure history",
            "family history": "Subjective - Family history",
            "objective": "Objective",
            "safety and handoff": "Safety and handoff",
        }
        merged: dict[str, list[str]] = {}
        for section in summary.physician_summary_sections:
            original_heading = section.heading.strip().rstrip(":")
            heading = heading_aliases.get(original_heading.casefold(), original_heading)
            points = [
                cls._strip_visible_source_ids(
                    cls._clean_internal_summary_labels(point)
                )
                for point in section.points
                if cls._strip_visible_source_ids(
                    cls._clean_internal_summary_labels(point)
                )
                and not cls._is_summary_confirmation_claim(point)
            ]
            merged.setdefault(heading, []).extend(points)
            changed = changed or heading != original_heading or points != section.points

        device_turns = [
            turn for turn in session.transcript
            if turn.get("speaker") == "device" and turn.get("measurements")
        ]
        if device_turns:
            objective = merged.setdefault("Objective", [])
            visible_objective = " ".join(objective)
            grouped_measurements = format_measurements(readings_from_turns(device_turns))
            generated_statements = {cls._device_measurement_statement(turn) for turn in device_turns}
            missing_objective = any(not cls._measurement_values_are_visible(visible_objective, turn) for turn in device_turns)
            remaining = [point for point in objective if point not in generated_statements and point != grouped_measurements]
            if missing_objective or len(remaining) != len(objective):
                merged["Objective"] = remaining + [grouped_measurements]
                changed = True
            visible_patient_summary = " ".join(summary.patient_summary_points)
            points, replaced = replace_measurement_points(summary.patient_summary_points, grouped_measurements)
            missing_from_patient_summary = any(
                not cls._measurement_values_are_visible(visible_patient_summary, turn) for turn in device_turns)
            if replaced:
                summary.patient_summary_points = points
                changed = True
            elif missing_from_patient_summary:
                summary.patient_summary_points.append(
                    "Your recorded measurements were: "
                    + grouped_measurements
                    + "."
                )
                changed = True

        required_defaults = {
            "Consultation context": "Pre-consultation information collection completed.",
            "Subjective - Chief concern": summary.chief_concern.strip(),
            "Subjective - History of present illness": summary.concise_narrative.strip(),
            "Safety and handoff": (
                "; ".join(summary.safety_flags)
                if summary.safety_flags
                else "No safety flags were recorded by the intake workflow."
            ),
        }
        if device_turns:
            required_defaults["Objective"] = "; ".join(
                cls._device_measurement_statement(turn) for turn in device_turns
            )
        for heading, point in required_defaults.items():
            if heading not in merged and point:
                merged[heading] = [point]
                changed = True

        physician_point_count = sum(len(points) for points in merged.values())
        if physician_point_count < 6:
            hpi = merged.setdefault("Subjective - History of present illness", [])
            existing = {point.casefold() for points in merged.values() for point in points}
            for fact in summary.facts:
                statement = cls._strip_visible_source_ids(
                    cls._clean_internal_summary_labels(fact.statement)
                )
                if statement and statement.casefold() not in existing:
                    hpi.append(statement)
                    existing.add(statement.casefold())
                    physician_point_count += 1
                    changed = True
                if physician_point_count >= 6:
                    break

        summary.facts = [
            fact
            for fact in summary.facts
            if not cls._is_summary_confirmation_claim(
                f"{fact.category} {fact.statement}"
            )
        ]

        allowed_order = [
            "Consultation context",
            "Subjective - Chief concern",
            "Subjective - History of present illness",
            "Subjective - Pertinent positives",
            "Subjective - Pertinent negatives",
            "Subjective - Relevant history",
            "Subjective - Medications",
            "Subjective - Allergies",
            "Subjective - Reproductive/OB history",
            "Subjective - Social/exposure history",
            "Subjective - Family history",
            "Objective",
            "Safety and handoff",
        ]
        summary.physician_summary_sections = [
            PhysicianSummarySection(heading=heading, points=merged[heading])
            for heading in allowed_order
            if merged.get(heading)
        ]
        if changed:
            repaired.generation_warnings.append(
                "Presentation-only summary defects were repaired locally."
            )
        return repaired

    # 功能：模型输出多次不合法时，按原始问答和测量构造可追溯的降级总结。
    @staticmethod
    def _fallback_summary(
        session: BaselineSession, reason: str, reason_code: str = "SUMMARY_VALIDATION_FAILED"
    ) -> BaselineSummaryOutput:
        """Build a fully grounded transcript summary when model formatting never validates."""
        record_fallback("summary_generation", "transcript_summary", reason_code)
        patient_points: list[str] = []
        physician_points: list[str] = []
        facts: list[BaselineSummaryFact] = []
        last_question: str | None = None
        first_patient_text: str | None = None
        objective_points: list[str] = []

        for turn in session.transcript:
            speaker = turn.get("speaker")
            if speaker == "assistant":
                last_question = str(turn.get("text") or "").strip() or None
                continue
            if speaker == "patient":
                answer = str(turn.get("text") or "").strip()
                if not answer:
                    continue
                first_patient_text = first_patient_text or answer
                if last_question:
                    patient_point = (
                        f'When asked "{last_question}", you answered "{answer}".'
                    )
                    physician_point = (
                        f'Question: "{last_question}" Patient response: "{answer}".'
                    )
                else:
                    patient_point = f'You reported: "{answer}".'
                    physician_point = f'Patient response: "{answer}".'
                patient_points.append(patient_point)
                physician_points.append(physician_point)
                facts.append(
                    BaselineSummaryFact(
                        category="history_of_present_illness",
                        statement=answer,
                        source_turn_ids=[str(turn.get("turn_id") or "")],
                        status=BaselineFactStatus.REPORTED,
                    )
                )
                last_question = None
                continue
            if speaker == "device":
                device = str(turn.get("device") or "device").replace("_", " ")
                values = json.dumps(
                    turn.get("measurements") or {}, ensure_ascii=False, sort_keys=True
                )
                statement = f"{device}: {values}"
                objective_points.append(statement)
                patient_points.append(f"A recorded measurement was {statement}.")
                facts.append(
                    BaselineSummaryFact(
                        category="objective",
                        statement=statement,
                        source_turn_ids=[str(turn.get("turn_id") or "")],
                        status=BaselineFactStatus.MEASURED,
                    )
                )

        if not patient_points:
            patient_points = [
                "You provided information for this pre-consultation intake."
            ]
        chief_concern = first_patient_text or "Not established in the recorded responses."
        sections = [
            PhysicianSummarySection(
                heading="Consultation context",
                points=[
                    "Fallback summary generated from the saved transcript after model-output validation failed."
                ],
            ),
            PhysicianSummarySection(
                heading="Subjective - Chief concern",
                points=[chief_concern],
            ),
            PhysicianSummarySection(
                heading="Subjective - History of present illness",
                points=physician_points or ["No patient response text was recorded."],
            ),
        ]
        if objective_points:
            sections.append(
                PhysicianSummarySection(
                    heading="Objective", points=objective_points
                )
            )
        sections.append(
            PhysicianSummarySection(
                heading="Safety and handoff",
                points=(
                    list(session.safety_flags)
                    if session.safety_flags
                    else ["Clinician review of the transcript-backed fallback is required."]
                ),
            )
        )
        summary = BaselineClinicianSummary(
            patient_summary_points=patient_points,
            chief_concern=chief_concern,
            concise_narrative=(
                "The saved patient responses and device measurements are reproduced "
                "without clinical interpretation in the sections below."
            ),
            physician_summary_sections=sections,
            facts=facts,
            unresolved_information=[
                "The model-generated summary did not pass output validation; clinician transcript review is required."
            ],
            safety_flags=list(session.safety_flags),
        )
        return BaselineSummaryOutput(
            clinician_summary=summary,
            review_required=True,
            safety_flags=list(session.safety_flags),
            fallback_used=True,
            generation_warnings=[reason],
        )

    # 功能：根据当前会话选择下一动作，并执行原工程的覆盖检查与结束条件。
    def decide(self, session: BaselineSession) -> BaselineModelDecision:
        correction_mode = session.phase == SessionPhase.CORRECTION
        if not session.coverage_state:
            session.coverage_state = _initial_coverage_state()
        # The chief concern is the patient's actual opening, including a
        # check-up/refill purpose. It must not depend on model bookkeeping.
        chief = session.coverage_state.get("chief_concern")
        if chief and chief.status == CoverageStatus.PENDING:
            opening = next((t for t in session.transcript
                            if t.get("speaker") == "patient"
                            and str(t.get("turn_id", "")).startswith("P")), None)
            if opening:
                chief.status = CoverageStatus.KNOWN
                chief.value_summary = str(opening.get("text") or "")
                chief.source_turn_ids = [str(opening["turn_id"])]
        # Route from the initial disclosure only. Later associated symptoms
        # must not silently switch the whole complaint protocol.
        patient_disclosures = session.patient_context.get("pre_intake_chief_concern") or next(
            (
                str(turn.get("text") or "")
                for turn in session.transcript
                if turn.get("speaker") == "patient" and not str(turn.get("turn_id", "")).startswith("B")
            ),
            "",
        )
        relevant_protocols = retrieve_relevant_protocols(
            self.complaint_protocol_library,
            patient_text=patient_disclosures,
            context_text=json.dumps(session.patient_context, ensure_ascii=False),
            patient_context=session.patient_context,
            max_protocols=2,
        )
        session.active_complaint_protocol_ids = [
            str(item["protocol_id"]) for item in relevant_protocols
        ]
        routine_history_targets = (
            self.require_routine_checkup_history(session)
            if not correction_mode and "common_07" in session.active_complaint_protocol_ids
            else []
        )
        protocol_required_targets = required_targets_for_protocols(relevant_protocols)
        sex_assigned = str(
            session.patient_context.get("sex_assigned_at_birth")
            or session.patient_context.get("sex")
            or ""
        ).strip().casefold()
        if sex_assigned in {"male", "m"}:
            protocol_required_targets = [
                item
                for item in protocol_required_targets
                if item["target_id"] != "vaccination_pregnancy_context"
            ]
        protocol_required_target_ids = {
            item["target_id"] for item in protocol_required_targets
        }
        for item in protocol_required_targets:
            target_id = item["target_id"]
            if target_id not in session.coverage_state:
                session.coverage_state[target_id] = CoverageTarget(
                    target_id=target_id,
                    label=item["label"],
                    priority=CoveragePriority(item["priority"]),
                    question_hint=item["question_hint"],
                    source=item.get("source", f"retrieved_protocol:{item['target_id']}"),
                    activation_condition=item.get("activation_condition"),
                    group_id=item.get("group_id"),
                    atom_key=item.get("atom_key"),
                )
        dynamic_required_targets = {
            target_id
            for target_id, target in session.coverage_state.items()
            if target_id not in GENERIC_COVERAGE_TARGET_IDS
            and target_id not in protocol_required_target_ids
            and target.priority in {CoveragePriority.P0, CoveragePriority.P1}
        }
        initialized_required_targets = (
            dynamic_required_targets | protocol_required_target_ids
        )
        coverage_plan_required = bool(
            not correction_mode
            and session.patient_turn_count >= 1
            and len(initialized_required_targets) < 4
        )
        interview_turns_remaining = max(
            0, self.settings.baseline_max_turns - session.patient_turn_count
        )
        current_core_blockers = [
            target_id
            for target_id in self.coverage_blockers(session)
            if target_id != "final_additional_concerns"
        ]
        core_completion_mode = bool(
            not correction_mode and 5 < interview_turns_remaining <= 10
        )
        background_audit_required = bool(
            not correction_mode
            and not session.background_completeness_audit_completed
            and (0 < interview_turns_remaining <= 5 or not current_core_blockers)
        )
        payload = {
            "mode": session.phase.value,
            "prompt_version": self.decision_prompt_version,
            "patient_context": session.patient_context,
            "is_new_patient": session.is_new_patient,
            "preferred_symptom_target_order": list(PREFERRED_SYMPTOM_TARGET_ORDER),
            "current_symptom_focus": {
                "unresolved_dimensions": [
                    {"target_id": key, "label": session.coverage_state[key].label,
                     "status": session.coverage_state[key].status.value}
                    for key in PREFERRED_SYMPTOM_TARGET_ORDER
                    if key in current_core_blockers
                ],
                "instruction": (
                    "For a stable patient, prefer the earliest meaningful unresolved "
                    "dimension before ordinary associated-symptom inventory or unrelated "
                    "background. First resolve any actual safety interruption; then "
                    "return here. Use all existing patient answers without repeating "
                    "them. A score or timing for a secondary symptom does not answer "
                    "the corresponding dimension for the primary symptom. This is "
                    "a flexible question-planning aid, not permission to infer facts."
                ),
            },
            "routine_checkup_history_policy": {
                "active": bool(routine_history_targets),
                "required_domain_target_ids": routine_history_targets,
                "instruction": (
                    "For a routine check-up, cover every applicable history domain, "
                    "not only history related to an acute symptom: medical, surgical, "
                    "medicines, allergies, OB/GYN, social and family history. Decompose "
                    "applicable domains into distinct unanswered atoms early; these "
                    "are P1, including for returning patients. Reuse reliable supplied "
                    "records and ask only missing or changed information. Use the "
                    "profile to decide age/anatomy-appropriate OB/GYN details; never "
                    "re-ask the supplied pregnancy_status or presume periods/prior "
                    "pregnancies. Unknown and refusal remain valid outcomes."
                    if routine_history_targets else
                    "Not a routine check-up: collect complaint-relevant history without forcing a preventive questionnaire."
                ),
            },
            "new_patient_background_topics": (
                NEW_PATIENT_BACKGROUND_TOPICS if session.is_new_patient else []
            ),
            "available_medical_devices": self.device_catalog,
            "device_workflow_context": DEVICE_WORKFLOW_CONTEXT,
            "patient_turn_count": session.patient_turn_count,
            "correction_questions_asked": session.correction_questions_asked,
            "correction_questions_remaining": (
                MAX_CORRECTION_QUESTIONS - session.correction_questions_asked
                if correction_mode
                else None
            ),
            "current_summary": (
                session.current_summary.model_dump(mode="json")
                if correction_mode and session.current_summary
                else None
            ),
            "active_safety_flags": session.safety_flags,
            "clinical_safety_rules": self.red_flag_engine.relevant_rules(
                session.transcript, session.patient_context
            ),
            "relevant_complaint_attention": relevant_protocols,
            "complaint_attention_fallback": (
                "No library section matched. Use the universal framework and "
                "general medical knowledge; do not force an unrelated protocol."
                if not relevant_protocols
                else None
            ),
            "atomic_coverage_plan": {
                "required_now": coverage_plan_required,
                "existing_dynamic_p0_p1_target_ids": sorted(dynamic_required_targets),
                "application_compiled_p0_p1_target_ids": sorted(
                    protocol_required_target_ids
                ),
                "minimum_dynamic_p0_p1_targets": 4,
                "application_supplied_protocol_target_ids": sorted(
                    protocol_required_target_ids
                ),
                "instruction": (
                    "On the first post-disclosure turn, create an atomic P0/P1 "
                    "coverage plan from the actual complaint, the retrieved protocol, "
                    "CLITAA/OLDCARTS gaps, relevant safety needs, and general medical "
                    "knowledge. Add at least four distinct useful targets before the "
                    "interview may finish. This is a minimum plan check, not permission "
                    "to omit other applicable targets. Do not copy case ground truth or "
                    "assume an answer."
                    if coverage_plan_required
                    else "The complaint-specific atomic plan is already initialized."
                ),
            },
            "relevant_background_completeness_audit": {
                "required_now": background_audit_required,
                "already_completed": session.background_completeness_audit_completed,
                "instruction": (
                    "At the start of the final five-turn window, review the current "
                    "complaints, retrieved protocols, patient context, coverage state, "
                    "and transcript for missing relevant background. Check relevant "
                    "medical and surgical history, prior episodes, medicines and doses, "
                    "allergies and reactions, and complaint-relevant family, social, "
                    "exposure, and reproductive history. For routine check-ups all applicable history domains are "
                    "P1 essentials, not optional P2 trivia. Add missing "
                    "applicable items as atomic P1 targets. Do not add generic or non-critical "
                    "background trivia, and do not repeat resolved facts. Set "
                    "background_completeness_audit_completed=true after performing the "
                    "audit, then ask the highest-priority missing target or continue "
                    "normally if no target is missing."
                    if background_audit_required
                    else "No background completeness audit is due on this turn."
                ),
            },
            "core_completion_mode": {
                "active": core_completion_mode,
                "instruction": (
                    "Use this pre-closeout window for unresolved P0, untouched or "
                    "partial P1, and clinically necessary measurements. Do not spend "
                    "these turns on generic background or final concerns."
                    if core_completion_mode
                    else "The pre-closeout core-completion window is not active."
                ),
            },
        }
        payload.update(
            {
                "coverage_state": [
                    target.model_dump(mode="json")
                    for target in session.coverage_state.values()
                ],
                "recent_transcript": session.transcript[
                    -self.settings.baseline_recent_transcript_turns :
                ],
                "last_question_target_id": session.last_question_target_id,
                "coverage_question_attempts": session.coverage_question_attempts,
                "coverage_atom_attempts": session.coverage_atom_attempts,
                "asked_information_ledger": [item for item in session.coverage_audit_log
                                             if "asked_question" in item][-12:],
                "locked_coverage_target_ids": sorted(session.locked_coverage_targets),
                "locked_coverage_atom_keys": sorted(session.locked_coverage_atoms),
                "interview_turns_remaining": interview_turns_remaining,
                "coverage_completion_mode": session.patient_turn_count
                >= max(1, self.settings.baseline_max_turns - 5),
            }
        )
        last_problem = "unknown decision output failure"
        for attempt in range(2):
            if attempt:
                record_model_retry()
            try:
                decision = self.llm.generate_structured(
                    system_prompt=self.system_prompt,
                    user_prompt=json.dumps(payload, ensure_ascii=False),
                    response_model=BaselineModelDecision,
                )
                self._normalize_primary_dimension_bundles(session, decision)
                proposed_required_ids = initialized_required_targets | {
                    target.target_id
                    for target in decision.new_coverage_targets
                    if target.target_id not in GENERIC_COVERAGE_TARGET_IDS
                    and target.priority in {CoveragePriority.P0, CoveragePriority.P1}
                }
                if (
                    coverage_plan_required
                    and len(proposed_required_ids) < 4
                    and attempt == 0
                ):
                    payload["atomic_coverage_plan_repair"] = {
                        "previous_output_rejected": True,
                        "current_dynamic_p0_p1_count": len(proposed_required_ids),
                        "minimum_required": 4,
                        "instruction": (
                            "Return a complete replacement decision with enough distinct "
                            "atomic complaint-specific P0/P1 targets to reach at least "
                            "four. Use the actual complaint, universal symptom framework, "
                            "safety needs, and retrieved protocol when available."
                        ),
                    }
                    continue
                if (
                    background_audit_required
                    and not decision.background_completeness_audit_completed
                    and attempt == 0
                ):
                    payload["background_completeness_audit_repair"] = {
                        "previous_output_rejected": True,
                        "instruction": (
                            "Perform the required relevant-background audit now. "
                            "Return a complete replacement decision, add any missing "
                            "atomic targets, and set "
                            "background_completeness_audit_completed=true."
                        ),
                    }
                    continue
                self.apply_coverage_decision(session, decision)
                if decision.background_completeness_audit_completed:
                    session.background_completeness_audit_completed = True
                    session.coverage_audit_log.append(
                        {
                            "patient_turn_count": session.patient_turn_count,
                            "relevant_background_completeness_audit": "completed",
                        }
                    )
                self._lock_exhausted_coverage_targets(session)
                if decision.action == BaselineAction.ASK and not correction_mode and attempt == 0:
                    ids = self._target_ids_for_decision(session, decision)
                    terminal = {CoverageStatus.KNOWN, CoverageStatus.DENIED,
                                CoverageStatus.UNKNOWN, CoverageStatus.REFUSED,
                                CoverageStatus.NOT_APPLICABLE}
                    invalid_ids = [i for i in ids if session.coverage_state[i].status in terminal
                                   or i in session.locked_coverage_targets
                                   or self._atom_key(session.coverage_state[i]) in session.locked_coverage_atoms]
                    atoms = {self._atom_key(session.coverage_state[i]) for i in ids}
                    if not ids or invalid_ids or len(atoms) > 2:
                        payload["question_target_repair"] = {
                            "invalid_target_ids": invalid_ids,
                            "too_many_spoken_atoms": len(atoms) > 2,
                            "instruction": "Return a replacement decision asking at most two separately answerable details. Map EVERY clause actually asked to an existing applicable unresolved atom in asked_target_ids. Do not hide several dimensions in one new atom, repeat resolved/unknown/refused/exhausted information, invent an alias to bypass an attempt limit, or ask a generic symptom question for a symptom-free visit. Leave other unanswered dimensions pending; never truncate a question.",
                            "updated_coverage_state": [t.model_dump(mode="json") for t in session.coverage_state.values()],
                        }
                        continue
                if (
                    decision.action == BaselineAction.PRESENT_SUMMARY
                    and session.phase != SessionPhase.CORRECTION
                    and self.coverage_blockers(session)
                    and attempt == 0
                ):
                    payload["premature_stop_repair"] = {
                        "previous_action_rejected": "present_summary",
                        "blocking_target_ids": self.coverage_blockers(session),
                        "instruction": (
                            "The application rejected the stopping decision because "
                            "required P0/P1 targets remain unresolved. Return an ask or "
                            "request_measurement decision for the single highest-priority "
                            "blocker, with all coverage updates supported by the latest "
                            "patient turn. Do not present the summary yet."
                        ),
                    }
                    continue
                return decision
            except Exception as exc:
                error_name = type(exc).__name__.lower()
                is_output_failure = (
                    isinstance(exc, ValidationError)
                    or "lengthfinishreason" in error_name
                    or (
                        isinstance(exc, RuntimeError)
                        and "no parsed output" in str(exc).lower()
                    )
                )
                if not is_output_failure:
                    raise
                last_problem = f"{type(exc).__name__}: {str(exc)[:500]}"
                if isinstance(exc, ValidationError):
                    repair = self._structured_output_repair(
                        exc, BaselineModelDecision
                    )
                else:
                    repair = {
                        "required_action": "regenerate_complete_replacement_object",
                        "response_schema": BaselineModelDecision.__name__,
                        "previous_output_was_rejected": True,
                        "validation_errors": [
                            {
                                "location": "root",
                                "message": last_problem,
                                "type": error_name,
                            }
                        ],
                        "instruction": (
                            "Return only one short complete decision object. Do not "
                            "repeat text, explain the error, or exceed the schema."
                        ),
                    }
                payload["structured_output_repair"] = repair
                if attempt == 0:
                    continue
        record_fallback("next_question", "prepare_summary", "DECISION_VALIDATION_FAILED")
        return BaselineModelDecision(
            action=BaselineAction.PRESENT_SUMMARY,
            review_required=True,
            generation_warnings=[
                "Decision-output fallback ended questioning after two invalid model "
                f"outputs: {last_problem}"
            ],
        )

    @staticmethod
    def _atom_key(target: CoverageTarget) -> str:
        return target.atom_key or target.target_id

    def word_coverage_question(self, session: BaselineSession, target: CoverageTarget) -> str:
        """Phrase a forced information goal, rather than reading an internal hint.

        Only used when a completeness/attempt guard overrides the normal next
        question. This call cannot change targets, clinical state or safety.
        """
        payload = {
            "task": "phrase_one_required_information_goal",
            "target": target.model_dump(mode="json"),
            "chief_concern": session.coverage_state.get("chief_concern").value_summary
                if session.coverage_state.get("chief_concern") else None,
            "patient_profile": {k: session.patient_context.get(k) for k in ("age", "sex", "pregnancy_status")},
            "recent_transcript": session.transcript[-self.settings.baseline_recent_transcript_turns:],
            "known_information": [{"label": t.label, "value": t.value_summary}
                                  for t in session.coverage_state.values()
                                  if t.status in {CoverageStatus.KNOWN, CoverageStatus.DENIED}],
        }
        try:
            result = self.llm.generate_structured(
                system_prompt=("Phrase one short, gentle intake question in everyday English, normally under 30 words. "
                    "The patient is at a Jano booth with onsite staff and supported devices available; "
                    "do not ask whether they have equipment at home or relocate this consultation. "
                    "Return action=ask, next_target_id equal to the supplied target_id, and next_question only. "
                    "The target is an information goal, not a sentence to read verbatim. Name the actual symptom rather than vague 'it'. "
                    "Ask only the unanswered component; do not repeat known facts, presume an allergy or undisclosed symptom, "
                    "or read workflow instructions aloud. Keep a caregiver as respondent when they are answering for a child. "
                    "Be caring without a repeated sympathy preface; use a short relevant acknowledgement only when helpful. "
                    "Do not diagnose, reassure clinically or change the safety decision."),
                user_prompt=json.dumps(payload, ensure_ascii=False),
                response_model=BaselineModelDecision,
            )
            text = (result.next_question or "").strip()
            if result.action == BaselineAction.ASK and result.next_target_id == target.target_id and text.endswith("?") and len(text.split()) <= 50:
                return text
        except Exception as exc:
            session.summary_generation_warnings.append(
                f"Question wording fallback for {target.target_id}: {type(exc).__name__}"
            )
        # A wording failure must not reveal internal instructions or fabricate
        # information. The original required goal remains unresolved.
        record_fallback("next_question", "fixed_question_wording", "QUESTION_WORDING_UNAVAILABLE")
        hint = target.question_hint.strip()
        if hint.endswith("?") and not re.search(r"\b(?:before closeout|review medical|audit|target_id|not meaningful)\b", hint, re.I):
            return hint
        return "What other health history would you like the clinician to know?"

    @staticmethod
    def _normalize_primary_dimension_bundles(
        session: BaselineSession, decision: BaselineModelDecision
    ) -> None:
        """Reuse existing dimensions when a model invents a combined primary atom.

        Only explicit universal dimension names are mapped, never clinical
        answers or secondary-symptom entities. A combined coverage update is
        NOT copied to the components: one answer may resolve only one part.
        """
        dimension_words = {
            'character': 'current_problem_character', 'quality': 'current_problem_character',
            'location': 'current_problem_location_distribution',
            'distribution': 'current_problem_location_distribution',
            'severity': 'current_problem_severity', 'intensity': 'current_problem_severity',
            'functional': 'current_problem_functional_impact',
            'impact': 'current_problem_functional_impact',
            'onset': 'current_problem_onset', 'duration': 'current_problem_duration',
            'course': 'current_problem_course', 'timing': 'current_problem_timing_pattern',
            'pattern': 'current_problem_timing_pattern',
            'relieving': 'relieving_factors', 'alleviating': 'relieving_factors',
            'aggravating': 'aggravating_factors',
            'treatment': 'treatment_tried', 'previous': 'previous_episodes',
        }
        aliases = {}
        canonical = set(GENERIC_TARGET_ATOM_KEYS.values())
        for target in decision.new_coverage_targets:
            key = target.atom_key or ''
            if not key.startswith('primary_symptom.') or key in canonical:
                continue
            parts = list(dict.fromkeys(dimension_words[word]
                for word in re.split(r'[_.-]+', key.split('.', 1)[1])
                if word in dimension_words and dimension_words[word] in session.coverage_state))
            if len(parts) > 1:
                aliases[target.target_id] = parts
        if not aliases:
            return
        original_next = decision.next_target_id
        if original_next in aliases:
            decision.next_target_id = aliases[original_next][0]
        asked = [original_next, *decision.asked_target_ids]
        decision.asked_target_ids = list(dict.fromkeys(
            part for key in asked if key
            for part in aliases.get(key, [key])))
        decision.new_coverage_targets = [t for t in decision.new_coverage_targets if t.target_id not in aliases]
        decision.coverage_updates = [u for u in decision.coverage_updates
            if u.target_id not in aliases or u.target_id in session.coverage_state]
        session.coverage_audit_log.append({
            'patient_turn_count': session.patient_turn_count,
            'primary_dimension_bundles_normalized': aliases,
            'combined_status_updates_not_fanned_out': True,
        })

    @staticmethod
    def _target_ids_for_decision(
        session: BaselineSession,
        decision: BaselineModelDecision,
    ) -> list[str]:
        values = [decision.next_target_id, *decision.asked_target_ids]
        return list(
            dict.fromkeys(
                str(value)
                for value in values
                if value and str(value) in session.coverage_state
            )
        )

    # 功能：列出仍待处理的重要覆盖目标，阻止常规流程过早进入总结。
    @staticmethod
    def require_routine_checkup_history(session: BaselineSession) -> list[str]:
        """Promote reusable history domains, never case-specific answers or new questions."""
        sex = str(session.patient_context.get("sex_assigned_at_birth")
                  or session.patient_context.get("sex") or "").strip().casefold()
        if not sex and isinstance(session.patient_context.get("patient"), dict):
            profile = session.patient_context["patient"]
            sex = str(profile.get("sex_assigned_at_birth") or profile.get("sex") or "").strip().casefold()
        required, promotions = [], []
        for target_id in ROUTINE_CHECKUP_HISTORY_TARGETS:
            if target_id == "reproductive_history" and sex in {"m", "male", "man"}:
                continue
            target = session.coverage_state.get(target_id)
            if target is None:
                continue
            if target.priority == CoveragePriority.P2:
                target.priority = CoveragePriority.P1
                promotions.append({"target_id": target_id, "from": "P2", "to": "P1"})
            required.append(target_id)
        if promotions:
            session.coverage_audit_log.append({"patient_turn_count": session.patient_turn_count,
                "reason": "routine_checkup_history_policy", "priority_changes": promotions})
        return required

    @staticmethod
    def coverage_blockers(session: BaselineSession) -> list[str]:
        # The service always initializes a coverage state for the tracked
        # interview workflow.  Do not let a provider bypass the stopping gate
        # merely by returning ``present_summary`` without any coverage_updates.
        # ``coverage_tracking_active`` is retained in snapshots for backward
        # compatibility, but the presence of the state is the authoritative
        # signal that the gate applies.
        if not session.coverage_state:
            return []
        blocking = {
            CoverageStatus.PENDING,
            CoverageStatus.PARTIAL,
            CoverageStatus.CONFLICTING,
        }
        unresolved = [
            target
            for target in session.coverage_state.values()
            if target.priority in {CoveragePriority.P0, CoveragePriority.P1}
            and target.status in blocking
            and target.target_id not in session.locked_coverage_targets
            and BaselineInterviewEngine._atom_key(target)
            not in session.locked_coverage_atoms
        ]
        # A deterministic fallback should always address safety before routine
        # completeness, even if the model omitted next_target_id or state updates.
        preferred_atoms = {
            GENERIC_TARGET_ATOM_KEYS[target_id]: rank
            for rank, target_id in enumerate(PREFERRED_SYMPTOM_TARGET_ORDER)
        }
        preferred_atoms[GENERIC_TARGET_ATOM_KEYS["chief_concern"]] = -1
        unresolved.sort(
            key=lambda target: (
                0 if target.priority == CoveragePriority.P0 else 1,
                1 if target.target_id == "final_additional_concerns" else 0,
                preferred_atoms.get(BaselineInterviewEngine._atom_key(target), len(preferred_atoms)),
            )
        )
        return [target.target_id for target in unresolved]

    # 功能：应用本轮模型的覆盖更新和新目标，记录来源、状态变化及审计信息。
    @staticmethod
    def apply_coverage_decision(
        session: BaselineSession, decision: BaselineModelDecision
    ) -> None:
        previous_target = session.coverage_state.get(session.last_question_target_id or '')
        answered_final = session.last_question_target_id == 'final_additional_concerns' or (
            previous_target is not None
            and BaselineInterviewEngine._atom_key(previous_target) == 'consultation.additional_concerns'
        )
        if decision.coverage_updates or decision.new_coverage_targets:
            session.coverage_tracking_active = True

        for new_target in decision.new_coverage_targets:
            if new_target.target_id in session.coverage_state:
                continue
            session.coverage_state[new_target.target_id] = CoverageTarget(
                **new_target.model_dump(mode="json")
            )

        valid_source_ids = {
            str(turn.get("turn_id"))
            for turn in session.transcript
            if turn.get("turn_id")
        }
        valid_source_ids.update(
            str(item.get("evidence_id"))
            for item in session.patient_context.get("record_evidence", [])
            if isinstance(item, dict) and item.get("evidence_id")
        )
        # HTTP background records use the same verifiable IDs as summary provenance.
        valid_source_ids.update(str(item['turn_id']) for item in session.patient_context.get('api_record_evidence', []))
        changes: list[dict[str, Any]] = []
        for update in decision.coverage_updates:
            target = session.coverage_state.get(update.target_id)
            if target is None:
                continue
            if (
                BaselineInterviewEngine._atom_key(target) == 'consultation.additional_concerns'
                and not answered_final
            ):
                # This locked target can only be resolved by the patient's
                # response to the actual final-concerns question. Do not allow a
                # model to infer completion from an unrelated answer.
                continue
            old_status = target.status
            valid_update_sources = list(
                dict.fromkeys(
                    source_id
                    for source_id in update.source_turn_ids
                    if source_id in valid_source_ids
                )
            )
            if not BaselineInterviewEngine._coverage_transition_allowed(
                target, update.status, valid_update_sources
            ):
                continue
            target.status = update.status
            target.inapplicable_due_to = None
            target.value_summary = update.value_summary
            target.source_turn_ids = list(
                dict.fromkeys(target.source_turn_ids + valid_update_sources)
            )
            if target.status not in {
                CoverageStatus.PENDING,
                CoverageStatus.PARTIAL,
                CoverageStatus.CONFLICTING,
            }:
                session.locked_coverage_targets.discard(target.target_id)
            changes.append(
                {
                    "target_id": target.target_id,
                    "from": old_status.value,
                    "to": target.status.value,
                    "sources": target.source_turn_ids,
                }
            )

        BaselineInterviewEngine._synchronize_coverage_atoms(session, changes)
        BaselineInterviewEngine._apply_coverage_dependencies(session, changes)
        # This is a model-assessed planning decision, never a clinical negative.
        # Only generic symptom atoms are affected; safety and complaint-specific
        # prenatal/vaccine/refill/background targets remain intact.
        applicability = decision.symptom_assessment_applicable
        chief = session.coverage_state.get("chief_concern")
        if applicability is not None and chief and chief.source_turn_ids:
            for target in session.coverage_state.values():
                if not BaselineInterviewEngine._atom_key(target).startswith("primary_symptom."):
                    continue
                if applicability is False and target.status == CoverageStatus.PENDING:
                    target.status = CoverageStatus.NOT_APPLICABLE
                    target.inapplicable_due_to = "visit_without_active_symptom"
                    target.value_summary = "Symptom-assessment dimension not applicable to the current visit purpose; this is not a symptom denial."
                    target.source_turn_ids = list(chief.source_turn_ids)
                    changes.append({"target_id": target.target_id, "to": "not_applicable", "reason": "visit_without_active_symptom"})
                elif applicability is True and target.inapplicable_due_to == "visit_without_active_symptom":
                    target.status = CoverageStatus.PENDING
                    target.inapplicable_due_to = None
                    target.value_summary = None
                    target.source_turn_ids = []
                    session.locked_coverage_targets.discard(target.target_id)
                    session.locked_coverage_atoms.discard(BaselineInterviewEngine._atom_key(target))
                    changes.append({"target_id": target.target_id, "to": "pending", "reason": "new_active_symptom"})

        if answered_final and session.phase == SessionPhase.INTERVIEW:
            BaselineInterviewEngine._apply_final_concerns_response(session, decision)
            BaselineInterviewEngine._synchronize_coverage_atoms(
                session, [{'target_id': 'final_additional_concerns'}])
        # A proposed/retried decision is not an emitted question. Only the
        # service's question-recording step may advance the answered target;
        # otherwise a retry can mistake an unrelated patient reply for the
        # answer to a closing question that was never actually sent.
        if changes or decision.new_coverage_targets or decision.state_summary:
            session.coverage_audit_log.append(
                {
                    "patient_turn_count": session.patient_turn_count,
                    "changes": changes,
                    "new_targets": [
                        target.target_id for target in decision.new_coverage_targets
                    ],
                    "state_summary": decision.state_summary,
                }
            )

    @staticmethod
    def _explicit_final_response(text: str) -> str | None:
        """Narrow legacy fallback; normal interpretation comes from the model."""
        value = re.sub(r"[^a-z0-9' ]+", ' ', text.lower().replace('’', "'"))
        value = ' '.join(value.split())
        if re.fullmatch(r"(?:(?:no|nope)(?: nothing else| no other concerns)?|none|nothing else|no other concerns|that's all|that is all)"
                        r"(?: (?:thanks|thank you))?", value):
            return 'no_additional_concerns'
        if re.match(r"^(?:i (?:would rather not|don't want to)|i'd rather not|"
                    r"prefer not to|please skip|skip that|i decline)\b", value):
            return 'refused'
        return None

    @staticmethod
    def _apply_final_concerns_response(session: BaselineSession,
                                      decision: BaselineModelDecision) -> None:
        target = session.coverage_state.get('final_additional_concerns')
        turn = next((t for t in reversed(session.transcript) if t.get('speaker') == 'patient'), None)
        if target is None or not turn:
            return
        kind = decision.final_concerns_response
        if kind is None:
            kind = BaselineInterviewEngine._explicit_final_response(turn.get('text') or '')
        # Legacy explicit denied/refused updates can close this actual question;
        # a generic known update is not proof that no further concerns exist.
        if kind is None and target.status in {CoverageStatus.DENIED, CoverageStatus.REFUSED}:
            return
        kind = kind or 'uncertain'
        attempts = session.coverage_atom_attempts.get(
            BaselineInterviewEngine._atom_key(target),
            session.coverage_question_attempts.get(target.target_id, 0))
        status = (CoverageStatus.DENIED if kind == 'no_additional_concerns'
                  else CoverageStatus.REFUSED if kind == 'refused'
                  else CoverageStatus.UNKNOWN if attempts >= 2 else CoverageStatus.PARTIAL)
        old_status = target.status
        target.status = status
        target.value_summary = (turn.get('text') or '').strip()
        if status == CoverageStatus.UNKNOWN:
            target.value_summary += ' [No explicit closeout confirmation; bounded attempts exhausted.]'
        source = turn.get('turn_id')
        if source:
            target.source_turn_ids = list(dict.fromkeys(target.source_turn_ids + [source]))
        if attempts < 2:
            session.locked_coverage_targets.discard(target.target_id)
            session.locked_coverage_atoms.discard(BaselineInterviewEngine._atom_key(target))
        session.coverage_audit_log.append(dict(patient_turn_count=session.patient_turn_count,
            final_concerns_response=kind, source_turn_id=source,
            from_status=old_status.value, to_status=status.value,
            explicit_closure=kind == 'no_additional_concerns'))

    @staticmethod
    def _apply_coverage_dependencies(
        session: BaselineSession, changes: list[dict[str, Any]]
    ) -> None:
        """Apply only explicit, evidence-backed parent/child applicability rules."""
        parent = session.coverage_state.get("allergies")
        child = session.coverage_state.get("allergy_reaction_details")
        if parent is None or child is None:
            return
        if parent.status == CoverageStatus.DENIED and parent.source_turn_ids:
            if child.status not in {CoverageStatus.PENDING, CoverageStatus.PARTIAL}:
                return
            old_status = child.status
            child.status = CoverageStatus.NOT_APPLICABLE
            child.inapplicable_due_to = parent.target_id
            child.value_summary = "Reaction details are not applicable: the patient explicitly denied allergies."
            child.source_turn_ids = list(dict.fromkeys(child.source_turn_ids + parent.source_turn_ids))
            session.locked_coverage_targets.discard(child.target_id)
            changes.append({"target_id": child.target_id, "from": old_status.value,
                            "to": child.status.value, "sources": child.source_turn_ids,
                            "dependency_source": parent.target_id})
        elif child.inapplicable_due_to == parent.target_id:
            # A later disclosure/conflict invalidates this derived N/A. Do not
            # copy the allergy's answer into its reaction-detail child.
            child.status = CoverageStatus.PENDING
            child.inapplicable_due_to = None
            child.value_summary = None
            changes.append({"target_id": child.target_id, "from": "not_applicable",
                            "to": "pending", "sources": child.source_turn_ids,
                            "dependency_reopened": parent.target_id})

    @staticmethod
    def _synchronize_coverage_atoms(
        session: BaselineSession,
        changes: list[dict[str, Any]],
    ) -> None:
        """Keep exact semantic atoms aligned while retaining their group labels."""
        changed_ids = [
            str(change.get("target_id"))
            for change in changes
            if change.get("target_id") in session.coverage_state
        ]
        for source_id in changed_ids:
            source = session.coverage_state[source_id]
            atom_key = BaselineInterviewEngine._atom_key(source)
            for sibling in session.coverage_state.values():
                if (
                    sibling.target_id == source_id
                    or BaselineInterviewEngine._atom_key(sibling) != atom_key
                    or sibling.status == source.status
                ):
                    continue
                old_status = sibling.status
                sibling.status = source.status
                sibling.value_summary = source.value_summary
                sibling.source_turn_ids = list(source.source_turn_ids)
                if sibling.status not in {
                    CoverageStatus.PENDING,
                    CoverageStatus.PARTIAL,
                    CoverageStatus.CONFLICTING,
                }:
                    session.locked_coverage_targets.discard(sibling.target_id)
                changes.append(
                    {
                        "target_id": sibling.target_id,
                        "from": old_status.value,
                        "to": sibling.status.value,
                        "sources": sibling.source_turn_ids,
                        "atom_source": source_id,
                        "atom_key": atom_key,
                    }
                )

    @staticmethod
    def _coverage_transition_allowed(
        target: CoverageTarget,
        new_status: CoverageStatus,
        new_sources: list[str],
    ) -> bool:
        old_status = target.status
        if new_status == old_status:
            return True
        if (
            target.priority == CoveragePriority.P0
            and target.target_id not in GENERIC_COVERAGE_TARGET_IDS
            and new_status
            in {
                CoverageStatus.KNOWN,
                CoverageStatus.DENIED,
                CoverageStatus.REFUSED,
                CoverageStatus.UNKNOWN,
                CoverageStatus.CONFLICTING,
            }
            and not new_sources
        ):
            return False
        if old_status in {CoverageStatus.PENDING, CoverageStatus.PARTIAL}:
            return True
        if new_status in {CoverageStatus.PENDING, CoverageStatus.PARTIAL}:
            return False
        genuinely_new = bool(set(new_sources) - set(target.source_turn_ids))
        if not genuinely_new:
            return False
        if old_status == CoverageStatus.CONFLICTING:
            return new_status in {
                CoverageStatus.KNOWN,
                CoverageStatus.DENIED,
                CoverageStatus.REFUSED,
                CoverageStatus.UNKNOWN,
            }
        if old_status in {CoverageStatus.UNKNOWN, CoverageStatus.REFUSED}:
            return new_status in {
                CoverageStatus.KNOWN,
                CoverageStatus.DENIED,
                CoverageStatus.CONFLICTING,
            }
        if old_status in {CoverageStatus.KNOWN, CoverageStatus.DENIED}:
            return new_status == CoverageStatus.CONFLICTING
        if old_status == CoverageStatus.NOT_APPLICABLE:
            return new_status in {
                CoverageStatus.KNOWN,
                CoverageStatus.DENIED,
                CoverageStatus.CONFLICTING,
            }
        return False

    @staticmethod
    def _synchronize_coverage_aliases(
        session: BaselineSession, changes: list[dict[str, Any]]
    ) -> None:
        """Compatibility entry point: aliases require the exact same semantic key.

        Never infer equivalence from target-name suffixes such as severity or
        onset: those may refer to different symptoms or different entities.
        """
        BaselineInterviewEngine._synchronize_coverage_atoms(session, changes)

    @staticmethod
    def _lock_exhausted_coverage_targets(session: BaselineSession) -> None:
        blocking = {
            CoverageStatus.PENDING,
            CoverageStatus.PARTIAL,
            CoverageStatus.CONFLICTING,
        }
        latest_patient_id = next(
            (
                str(turn["turn_id"])
                for turn in reversed(session.transcript)
                if turn.get("speaker") == "patient" and turn.get("turn_id")
            ),
            None,
        )
        locked_now: list[str] = []
        atom_attempts = dict(session.coverage_atom_attempts)
        # Backward-compatible sessions may predate atom-level counters.
        for target_id, attempts in session.coverage_question_attempts.items():
            target = session.coverage_state.get(target_id)
            if target is None:
                continue
            atom_attempts.setdefault(
                BaselineInterviewEngine._atom_key(target), attempts
            )
        for atom_key, attempts in atom_attempts.items():
            targets = [
                target
                for target in session.coverage_state.values()
                if BaselineInterviewEngine._atom_key(target) == atom_key
            ]
            if not targets:
                continue
            # A broad universal safety screen gets one attempt. A useful second
            # question must be a narrower complaint-specific safety atom.
            is_broad_safety_screen = atom_key == "safety.immediate_screen" or any(
                target.target_id == "immediate_safety_screen" for target in targets
            )
            attempt_limit = 1 if is_broad_safety_screen else 2
            if attempts < attempt_limit or atom_key in session.locked_coverage_atoms:
                continue
            unresolved_targets = [
                target for target in targets if target.status in blocking
            ]
            if not unresolved_targets:
                continue
            session.locked_coverage_atoms.add(atom_key)
            for target in unresolved_targets:
                session.locked_coverage_targets.add(target.target_id)
                locked_now.append(target.target_id)
                if target.priority == CoveragePriority.P0:
                    session.review_required = True
                if target.status == CoverageStatus.PENDING:
                    target.status = CoverageStatus.UNKNOWN
                    target.value_summary = (
                        "The information was not obtained after the focused attempt "
                        "limit; preserve as unknown for clinician follow-up."
                    )
                    if latest_patient_id:
                        target.source_turn_ids = list(
                            dict.fromkeys(target.source_turn_ids + [latest_patient_id])
                        )
        if locked_now:
            session.coverage_audit_log.append(
                {
                    "patient_turn_count": session.patient_turn_count,
                    "locked_after_attempt_limit": locked_now,
                    "locked_atom_keys": sorted(session.locked_coverage_atoms),
                }
            )

    # 功能：提供可复用的原始记录总结入口，供严格接口映射失败时调用。
    def fallback_summary(
        self, session: BaselineSession, reason: str, reason_code: str = "SUMMARY_VALIDATION_FAILED"
    ) -> BaselineSummaryOutput:
        return self._fallback_summary(session, reason, reason_code)

    # 功能：使用完整会话生成总结，执行格式和来源检查，必要时修复或安全降级。
    def summarize(self, session: BaselineSession) -> BaselineSummaryOutput:
        if self.summary_start_observer is not None:
            self.summary_start_observer()
        # Generate from primary evidence, never a previous generated summary.
        # Keep saved history intact for audit; it is not model input here.
        source_context = deepcopy(session.patient_context)
        source_context.pop('previous_api_facts', None)
        payload = {
            "mode": "summary_only",
            "prompt_version": SUMMARY_PROMPT_VERSION,
            "patient_context": source_context,
            "transcript": session.transcript,
            "is_new_patient": session.is_new_patient,
            "available_medical_devices": self.device_catalog,
            "device_workflow_context": DEVICE_WORKFLOW_CONTEXT,
            "patient_turn_count": session.patient_turn_count,
            "active_safety_flags": session.safety_flags,
            "display_group_contract": {
                "local_keys": "Assign display_id to every fact and copy exact IDs into fact_keys, never list positions.",
                "patient": "Use brief plain-English bullets by topic, with medications and allergies separate. Group text has no heading; the application adds headings. Exclude ALL objective facts and ordinary/important unknown gaps from both text AND fact_keys. Keep safety gaps/conflicts separate. Merge closing recaps into the earlier topic. Reflect explicit corrections to registration, without claiming objective confirmation.",
                "physician": "Populate every applicable collected category independently. Each group uses exactly one subjective category. Keep chief complaint, HPI, pertinent negatives and medications separate, including symptom-relief medicines. Synthesize only within a category, with standard medical terms. Do not duplicate the same detail across sections or invent facts to fill an empty section. Keep unknown/conflicting/record-supplied facts separate from known facts.",
                "evidence": "Only reference facts actually expressed. A brief recap of earlier symptoms adds source support, not a new standalone fact or display point. Never claim the summary is confirmed.",
            },
            "instruction": (
                "Generate both factual summaries afresh from the complete original transcript, "
                "returned measurements and authorized backend records. Do not ask another question. "
                "Use the latest patient corrections, preserve unresolved conflicts, and "
                "include no diagnosis, inference, assessment, or treatment advice. "
                "Do not use previous generated summaries or derived coverage notes as evidence. "
                "Set supersedes_fact_id to null; for an actual correction, identify the original "
                "evidence in corrects_source_turn_ids. Include only facts supported by valid source IDs."
            ),
        }
        last_problem = "unknown summary validation failure"
        for attempt in range(1, MAX_SUMMARY_GENERATION_ATTEMPTS + 1):
            if attempt > 1:
                record_model_retry()
            try:
                output = self.llm.generate_structured(
                    system_prompt=self.summary_prompt,
                    user_prompt=json.dumps(payload, ensure_ascii=False),
                    response_model=BaselineSummaryOutput,
                )
            except ValidationError as exc:
                last_problem = str(exc)
                payload["structured_output_repair"] = self._structured_output_repair(
                    exc, BaselineSummaryOutput
                )
                if "Patient-facing summary must contain visible factual text" in str(exc):
                    payload["instruction"] += (
                        " The previous generation failed validation because "
                        "patient_summary_points was empty or contained no visible text."
                    )
            else:
                repaired = self._repair_summary_quality_locally(output, session)
                issues = self._summary_quality_issues(repaired, session)
                if not issues:
                    return repaired
                provenance_only = all(
                    issue.startswith("provenance: ") for issue in issues
                )
                if (
                    attempt == MAX_SUMMARY_GENERATION_ATTEMPTS
                    and provenance_only
                ):
                    record_fallback("summary_generation", "flag_unresolved_provenance", "INVALID_SUMMARY_PROVENANCE")
                    return self._degrade_unresolved_provenance(repaired, session)
                last_problem = "; ".join(issues)
                payload["structured_output_repair"] = {
                    "required_action": "regenerate_complete_replacement_summary",
                    "response_schema": BaselineSummaryOutput.__name__,
                    "previous_output_was_rejected": True,
                    "quality_issues": issues,
                    "instruction": (
                        "Regenerate the entire summary. Correct every listed issue; do "
                        "not return a patch, explanation, or internal JSON field as text. "
                        "For provenance issues, inspect the supplied transcript again and "
                        "copy only source IDs whose turn content actually supports the fact."
                    ),
                }
            payload["instruction"] += (
                " Regenerate the complete summary. Use concise grouped patient-facing "
                "points addressed to 'You', without padding to a minimum count, "
                "and include all required physician sections. Keep all evidence in facts."
            )
            if attempt == MAX_SUMMARY_GENERATION_ATTEMPTS:
                break
        return self._fallback_summary(
            session,
            "Summary fallback used after "
            f"{MAX_SUMMARY_GENERATION_ATTEMPTS} invalid model outputs: {last_problem}",
        )


class BaselineInterviewService:
    """In-process baseline service with patient summary confirmation and correction."""

    # 功能：初始化原问诊流程，可注入引擎并选择延后生成总结。
    def __init__(
        self,
        llm: LLMClient | None = None,
        settings: Settings | None = None,
        *,
        engine: BaselineInterviewEngine | None = None,
        defer_summary: bool = False,
    ):
        self.settings = settings or get_settings()
        self._llm = llm
        self._engine: BaselineInterviewEngine | None = engine
        self.defer_summary = defer_summary
        self.measurement_safety = MeasurementSafetyEngine()
        self.red_flag_safety = RedFlagEngine(enabled=self.settings.enable_local_text_rules)
        self._sessions: dict[str, BaselineSession] = {}
        self._sessions_lock = Lock()

    # 功能：按需创建或返回原服务的模型客户端。
    @property
    def llm(self) -> LLMClient:
        if self._llm is None:
            self._llm = create_llm_client(self.settings)
        return self._llm

    # 功能：按需创建或返回原问诊引擎，允许接口适配层注入共享的无会话引擎。
    @property
    def engine(self) -> BaselineInterviewEngine:
        if self._engine is None:
            self._engine = BaselineInterviewEngine(self.llm, self.settings)
        return self._engine

    # 功能：导出包含对话、覆盖清单和总结状态的会话快照，供持久化与恢复。
    def export_session(self, session_id: str) -> dict[str, Any]:
        """Return a JSON-serializable snapshot suitable for durable resume."""
        with self._sessions_lock:
            session = self._sessions.get(session_id)
        if session is None:
            raise KeyError(session_id)
        with session.lock:
            return deepcopy({
                "session_id": session_id,
                "patient_context": session.patient_context,
                "transcript": session.transcript,
                "is_new_patient": session.is_new_patient,
                "patient_turn_count": session.patient_turn_count,
                "measurement_turn_count": session.measurement_turn_count,
                "phase": session.phase.value,
                "correction_questions_asked": session.correction_questions_asked,
                "current_summary": (
                    session.current_summary.model_dump(mode="json")
                    if session.current_summary
                    else None
                ),
                "summary_trigger": session.summary_trigger,
                "summary_fallback_used": session.summary_fallback_used,
                "summary_generation_warnings": session.summary_generation_warnings,
                "review_required": session.review_required,
                "safety_flags": session.safety_flags,
                "measurement_abnormal_counts": session.measurement_abnormal_counts,
                "coverage_state": {
                    key: target.model_dump(mode="json")
                    for key, target in session.coverage_state.items()
                },
                "coverage_tracking_active": session.coverage_tracking_active,
                "last_question_target_id": session.last_question_target_id,
                "coverage_question_attempts": session.coverage_question_attempts,
                "coverage_atom_attempts": session.coverage_atom_attempts,
                "locked_coverage_targets": sorted(session.locked_coverage_targets),
                "locked_coverage_atoms": sorted(session.locked_coverage_atoms),
                "coverage_audit_log": session.coverage_audit_log,
                "active_complaint_protocol_ids": (
                    session.active_complaint_protocol_ids
                ),
                "background_completeness_audit_completed": (
                    session.background_completeness_audit_completed
                ),
            })

    # 功能：从快照重建原服务会话，包括覆盖状态、风险记录和当前总结。
    def restore_session(
        self, snapshot: dict[str, Any], *, replace: bool = False
    ) -> str:
        """Restore an exported session without replaying model calls."""
        session_id = str(snapshot["session_id"])
        current_summary = snapshot.get("current_summary")
        session = BaselineSession(
            patient_context=dict(snapshot.get("patient_context") or {}),
            transcript=list(snapshot.get("transcript") or []),
            is_new_patient=bool(snapshot.get("is_new_patient", False)),
            patient_turn_count=int(snapshot.get("patient_turn_count", 0)),
            measurement_turn_count=int(snapshot.get("measurement_turn_count", 0)),
            phase=SessionPhase(snapshot.get("phase", SessionPhase.INTERVIEW.value)),
            correction_questions_asked=int(
                snapshot.get("correction_questions_asked", 0)
            ),
            current_summary=(
                BaselineClinicianSummary.model_validate(current_summary)
                if current_summary
                else None
            ),
            summary_trigger=(
                str(snapshot["summary_trigger"])
                if snapshot.get("summary_trigger")
                else None
            ),
            summary_fallback_used=bool(
                snapshot.get("summary_fallback_used", False)
            ),
            summary_generation_warnings=list(
                snapshot.get("summary_generation_warnings") or []
            ),
            review_required=bool(snapshot.get("review_required", False)),
            safety_flags=list(snapshot.get("safety_flags") or []),
            measurement_abnormal_counts={
                str(key): int(value)
                for key, value in dict(
                    snapshot.get("measurement_abnormal_counts") or {}
                ).items()
            },
            coverage_state={
                str(key): CoverageTarget.model_validate(value)
                for key, value in dict(snapshot.get("coverage_state") or {}).items()
            },
            coverage_tracking_active=bool(
                snapshot.get("coverage_tracking_active", False)
            ),
            last_question_target_id=snapshot.get("last_question_target_id"),
            coverage_question_attempts={
                str(key): int(value)
                for key, value in dict(
                    snapshot.get("coverage_question_attempts") or {}
                ).items()
            },
            coverage_atom_attempts={
                str(key): int(value)
                for key, value in dict(
                    snapshot.get("coverage_atom_attempts") or {}
                ).items()
            },
            locked_coverage_targets={
                str(value)
                for value in snapshot.get("locked_coverage_targets", [])
            },
            locked_coverage_atoms={
                str(value)
                for value in snapshot.get("locked_coverage_atoms", [])
            },
            coverage_audit_log=list(snapshot.get("coverage_audit_log") or []),
            active_complaint_protocol_ids=list(
                snapshot.get("active_complaint_protocol_ids") or []
            ),
            background_completeness_audit_completed=bool(
                snapshot.get("background_completeness_audit_completed", False)
            ),
        )
        if not session.coverage_state:
            session.coverage_state = _initial_coverage_state()
        for obsolete_target in (
            "baseline_blood_pressure",
            "baseline_pulse_oximetry",
            "baseline_temperature",
        ):
            session.coverage_state.pop(obsolete_target, None)
        with self._sessions_lock:
            if session_id in self._sessions and not replace:
                raise ValueError(f"Session already exists: {session_id}")
            self._sessions[session_id] = session
        return session_id

    # 功能：提供原单轮问诊入口，失败时恢复快照，并补充覆盖信息和响应耗时。
    def process_turn(
        self,
        *,
        message: str | None = None,
        session_id: str | None = None,
        patient_context: dict[str, Any] | None = None,
        is_new_patient: bool | None = None,
        measurements: list[DeviceMeasurementInput] | None = None,
    ) -> BaselineTurnResult:
        started_at = perf_counter()
        snapshot = self.export_session(session_id) if session_id is not None else None
        try:
            result = self._process_turn(
                message=message,
                session_id=session_id,
                patient_context=patient_context,
                is_new_patient=is_new_patient,
                measurements=measurements,
            )
        except Exception:
            # A model or structured-output failure may happen after the patient
            # turn was appended. Restore the exact pre-turn state so a safe
            # automatic retry cannot duplicate answers or measurements.
            if snapshot is not None:
                self.restore_session(snapshot, replace=True)
            raise
        result.response_latency_ms = round((perf_counter() - started_at) * 1000, 2)
        with self._sessions_lock:
            result_session = self._sessions.get(result.session_id)
        result.prompt_version = (
            f"{self.engine.decision_prompt_version}+{SUMMARY_PROMPT_VERSION}"
        )
        result.interview_mode = "coverage_tracked"
        if result_session is not None:
            result.coverage_state = list(result_session.coverage_state.values())
            result.coverage_blockers = self.engine.coverage_blockers(result_session)
            result.active_complaint_protocol_ids = list(
                result_session.active_complaint_protocol_ids
            )
        return result

    # 功能：执行原单轮问诊：记录输入、先查安全、处理测量，再推进对话或确认流程。
    def _process_turn(
        self,
        *,
        message: str | None = None,
        session_id: str | None = None,
        patient_context: dict[str, Any] | None = None,
        is_new_patient: bool | None = None,
        measurements: list[DeviceMeasurementInput] | None = None,
    ) -> BaselineTurnResult:
        clean_message = message.strip() if message else ""
        supplied_measurements = measurements or []

        if session_id is None:
            session_id = uuid4().hex
            initial_context = dict(patient_context or {})
            resolved_new_patient = (
                is_new_patient
                if is_new_patient is not None
                else self._context_indicates_new_patient(initial_context)
            )
            session = BaselineSession(
                patient_context=initial_context,
                is_new_patient=resolved_new_patient,
                coverage_state=_initial_coverage_state(),
                coverage_tracking_active=True,
            )
            with self._sessions_lock:
                self._sessions[session_id] = session
            if not clean_message and not supplied_measurements:
                self._append_assistant_turn(session, OPENING_MESSAGE)
                return BaselineTurnResult(
                    session_id=session_id,
                    status="question",
                    patient_message=OPENING_MESSAGE,
                    next_question=OPENING_QUESTION,
                    patient_turn_count=0,
                    measurement_turn_count=0,
                    is_new_patient=session.is_new_patient,
                    model=self.settings.llm_model,
                )
        else:
            with self._sessions_lock:
                session = self._sessions.get(session_id)
            if session is None:
                raise KeyError(session_id)

        if not clean_message and not supplied_measurements:
            raise ValueError("Provide a patient message or at least one measurement.")

        with session.lock:
            if session.phase in {SessionPhase.COMPLETED, SessionPhase.ESCALATED}:
                raise RuntimeError("interview is already complete")
            if patient_context:
                session.patient_context.update(patient_context)
            if is_new_patient is not None:
                session.is_new_patient = is_new_patient

            if clean_message:
                self._append_patient_turn(session, clean_message)
                text_safety = self.red_flag_safety.assess_message(
                    clean_message, session.patient_context
                )
                if text_safety.action == SafetyAction.ESCALATE:
                    return self._safety_escalation(
                        session_id, session, text_safety
                    )

            repeat_request: tuple[DeviceMeasurementInput, SafetyAssessment] | None = None
            for measurement in supplied_measurements:
                assessment = self.measurement_safety.assess(
                    device=measurement.device.value,
                    measurements=measurement.measurements,
                    quality_status=measurement.quality_status,
                    patient_context=session.patient_context,
                    prior_abnormal_counts=session.measurement_abnormal_counts,
                )
                self._append_measurement_turn(session, measurement, assessment)
                for finding in assessment.findings:
                    if finding.status in {"abnormal", "repeat_required"}:
                        metric = finding.metric or "quality"
                        key = f"{measurement.device.value}:{metric}"
                        session.measurement_abnormal_counts[key] = (
                            session.measurement_abnormal_counts.get(key, 0) + 1
                        )
                if assessment.action == SafetyAction.ESCALATE:
                    return self._safety_escalation(
                        session_id, session, assessment
                    )
                if assessment.action == SafetyAction.FLAG:
                    self._merge_safety(
                        session, True, assessment.safety_flags
                    )
                elif assessment.action == SafetyAction.REPEAT and repeat_request is None:
                    repeat_request = (measurement, assessment)

            if repeat_request is not None:
                return self._measurement_repeat_result(
                    session_id, session, *repeat_request
                )

            if session.phase == SessionPhase.CONFIRMATION:
                return self._handle_confirmation(
                    session_id,
                    session,
                    clean_message,
                    has_measurements=bool(supplied_measurements),
                )

            return self._advance(session_id, session)

    # 功能：生成原问诊流程的复测请求，保留原设备及复测说明。
    def _measurement_repeat_result(
        self,
        session_id: str,
        session: BaselineSession,
        measurement: DeviceMeasurementInput,
        assessment: SafetyAssessment,
    ) -> BaselineTurnResult:
        instruction = assessment.repeat_instruction or (
            f"Please repeat the {measurement.device.value.replace('_', ' ')} once."
        )
        message = "That reading needs to be checked once more. " + instruction
        request = DeviceMeasurementRequest(
            device=measurement.device,
            requested_measurement="quality-controlled repeat of the previous reading",
            patient_instruction=instruction,
        )
        self._append_assistant_turn(session, message)
        return BaselineTurnResult(
            session_id=session_id,
            status="measurement_request",
            patient_message=message,
            device_request=request,
            review_required=session.review_required,
            safety_flags=session.safety_flags,
            patient_turn_count=session.patient_turn_count,
            measurement_turn_count=session.measurement_turn_count,
            correction_questions_asked=session.correction_questions_asked,
            is_new_patient=session.is_new_patient,
            model=self.settings.llm_model,
        )

    # 功能：记录已由规则确认的升级信息，停止常规提问并返回人工处理提示。
    def _safety_escalation(
        self,
        session_id: str,
        session: BaselineSession,
        assessment: SafetyAssessment,
    ) -> BaselineTurnResult:
        self._merge_safety(session, True, assessment.safety_flags)
        session.phase = SessionPhase.ESCALATED
        message = (
            "This information needs immediate review. I’m alerting the clinician "
            "and on-site staff now."
        )
        self._append_assistant_turn(session, message)
        return BaselineTurnResult(
            session_id=session_id,
            status="escalate",
            patient_message=message,
            review_required=True,
            safety_flags=session.safety_flags,
            patient_turn_count=session.patient_turn_count,
            measurement_turn_count=session.measurement_turn_count,
            correction_questions_asked=session.correction_questions_asked,
            is_new_patient=session.is_new_patient,
            model=self.settings.llm_model,
        )

    # 功能：处理原终端流程的确认文字或修改意见，按需进入修改阶段。
    def _handle_confirmation(
        self,
        session_id: str,
        session: BaselineSession,
        message: str,
        *,
        has_measurements: bool,
    ) -> BaselineTurnResult:
        if message and not has_measurements and self._is_confirmation(message):
            session.phase = SessionPhase.COMPLETED
            closing = (
                "Thank you for confirming. I’ve recorded the information for your clinician "
                "to review."
            )
            self._append_assistant_turn(session, closing)
            return BaselineTurnResult(
                session_id=session_id,
                status="completed",
                patient_message=closing,
                patient_summary=(
                    session.current_summary.patient_facing_summary
                    if session.current_summary
                    else None
                ),
                clinician_summary=session.current_summary,
                patient_confirmed=True,
                summary_trigger=session.summary_trigger,
                summary_fallback_used=session.summary_fallback_used,
                summary_generation_warnings=session.summary_generation_warnings,
                review_required=session.review_required,
                safety_flags=session.safety_flags,
                patient_turn_count=session.patient_turn_count,
                measurement_turn_count=session.measurement_turn_count,
                correction_questions_asked=session.correction_questions_asked,
                is_new_patient=session.is_new_patient,
                model=self.settings.llm_model,
            )

        session.phase = SessionPhase.CORRECTION
        session.correction_questions_asked = 0
        session.summary_trigger = None
        return self._advance(session_id, session)

    # 功能：公开原工程覆盖清单工厂，供接口恢复新旧会话时复用。
    @staticmethod
    def initial_coverage_state() -> dict[str, CoverageTarget]:
        return _initial_coverage_state()

    # 功能：公开复用原业务推进流程，接口层无需重新实现覆盖门槛和结束判断。
    def next_step(self, session: BaselineSession, session_id: str) -> BaselineTurnResult:
        return self._advance(session_id, session)

    # 功能：保存总结触发原因并返回生成中状态，把慢速总结留给后台任务。
    def _defer_summary(self, session_id: str, session: BaselineSession, trigger: str) -> BaselineTurnResult:
        session.summary_trigger = trigger
        return BaselineTurnResult(
            session_id=session_id, status="summary_generating",
            patient_message="The consultation summary is being prepared.",
            patient_turn_count=session.patient_turn_count,
            measurement_turn_count=session.measurement_turn_count,
            is_new_patient=session.is_new_patient, model=self.settings.llm_model,
            review_required=session.review_required, safety_flags=session.safety_flags,
            summary_trigger=trigger,
            summary_generation_warnings=session.summary_generation_warnings,
        )

    # 功能：复用原问诊流程推进下一步，执行覆盖门槛、最后补充顺序和总结触发规则。
    def _advance(
        self, session_id: str, session: BaselineSession
    ) -> BaselineTurnResult:
        must_summarize = (
            session.phase == SessionPhase.INTERVIEW
            and session.patient_turn_count >= self.settings.baseline_max_turns
        ) or (
            session.phase == SessionPhase.CORRECTION
            and session.correction_questions_asked >= MAX_CORRECTION_QUESTIONS
        )

        if must_summarize:
            self._resolve_final_concerns_at_turn_limit(session)
            summary_trigger = (
                "max_interview_turns"
                if session.phase == SessionPhase.INTERVIEW
                else "max_correction_questions"
            )
            if self.defer_summary:
                return self._defer_summary(session_id, session, summary_trigger)
            summary_output = self.engine.summarize(session)
            return self._present_summary(
                session_id,
                session,
                summary_output.clinician_summary,
                summary_output.review_required,
                summary_output.safety_flags,
                summary_trigger=summary_trigger,
                summary_fallback_used=summary_output.fallback_used,
                summary_generation_warnings=summary_output.generation_warnings,
            )

        decision = self.engine.decide(session)
        if decision.action == BaselineAction.ESCALATE:
            # Universal text red flags and critical device thresholds are
            # intercepted deterministically before the model is called. A model
            # escalation at this point is therefore advisory only: unanswered
            # screening questions, uncertainty, or refusal must never be
            # promoted to a confirmed L4 emergency.
            self._merge_safety(session, True, decision.safety_flags)
            decision.action = BaselineAction.PRESENT_SUMMARY
            decision.generation_warnings.append(
                "A model-requested escalation had no deterministic L4 trigger and "
                "was downgraded to clinician review."
            )
        decision = self._enforce_attempt_limit_selection(session, decision)
        decision = self._enforce_initial_symptom_description(session, decision)
        decision = self._enforce_question_burden(session, decision)
        decision = self._enforce_closeout_priority(session, decision)
        decision = self._enforce_final_concerns_order(session, decision)
        decision = self._enforce_second_attempt_explanation(session, decision)
        self._neutralize_optional_prefaces(session, decision)
        if decision.action == BaselineAction.PRESENT_SUMMARY:
            # Correction mode is deliberately narrow: after the patient reviews
            # a summary, clarify only their correction/addition and regenerate.
            # Unresolved intake coverage is already preserved in the handoff and
            # must not reopen the full interview during summary confirmation.
            blockers = (
                []
                if session.phase == SessionPhase.CORRECTION
                else self.engine.coverage_blockers(session)
            )
            if blockers:
                self._merge_safety(
                    session, decision.review_required, decision.safety_flags
                )
                target = session.coverage_state[blockers[0]]
                acknowledgement = self._attempt_aware_acknowledgement(
                    session,
                    target.target_id,
                    "Thank you. I need one more detail.",
                )
                question = self._render_blocker_question(session, target, allow_model=not any(
                    "Decision-output fallback" in w for w in decision.generation_warnings))
                decision.action = BaselineAction.ASK
                decision.next_target_id = target.target_id
                decision.asked_target_ids = [target.target_id]
                self._record_coverage_question(session, decision)
                patient_message = f"{acknowledgement} {question}".strip()
                self._append_assistant_turn(session, patient_message)
                return BaselineTurnResult(
                    session_id=session_id,
                    status="question",
                    patient_message=patient_message,
                    next_question=question,
                    review_required=session.review_required,
                    safety_flags=session.safety_flags,
                    summary_generation_warnings=decision.generation_warnings,
                    patient_turn_count=session.patient_turn_count,
                    measurement_turn_count=session.measurement_turn_count,
                    correction_questions_asked=session.correction_questions_asked,
                    is_new_patient=session.is_new_patient,
                    model=self.settings.llm_model,
                )
            if self.defer_summary:
                self._merge_safety(session, decision.review_required, decision.safety_flags)
                session.summary_generation_warnings = list(decision.generation_warnings)
                return self._defer_summary(session_id, session, "model_information_sufficient")
            summary_output = self.engine.summarize(session)
            return self._present_summary(
                session_id,
                session,
                summary_output.clinician_summary,
                decision.review_required or summary_output.review_required,
                decision.safety_flags + summary_output.safety_flags,
                summary_trigger="model_information_sufficient",
                summary_fallback_used=summary_output.fallback_used,
                summary_generation_warnings=(
                    decision.generation_warnings
                    + summary_output.generation_warnings
                ),
            )

        if decision.action == BaselineAction.REQUEST_MEASUREMENT:
            if session.phase == SessionPhase.CORRECTION:
                session.correction_questions_asked += 1
            acknowledgement = (decision.acknowledgement or "").strip()
            request = decision.device_request
            if request is None:
                raise RuntimeError("The model did not return a device request.")
            patient_message = (
                f"{acknowledgement} {request.patient_instruction}".strip()
            )
            self._record_coverage_question(session, decision)
            self._append_assistant_turn(session, patient_message)
            self._merge_safety(session, decision.review_required, decision.safety_flags)
            return BaselineTurnResult(
                session_id=session_id,
                status="measurement_request",
                patient_message=patient_message,
                device_request=request,
                review_required=session.review_required,
                safety_flags=session.safety_flags,
                patient_turn_count=session.patient_turn_count,
                measurement_turn_count=session.measurement_turn_count,
                correction_questions_asked=session.correction_questions_asked,
                is_new_patient=session.is_new_patient,
                model=self.settings.llm_model,
            )

        if session.phase == SessionPhase.CORRECTION:
            session.correction_questions_asked += 1
        acknowledgement = (decision.acknowledgement or "").strip()
        question = (decision.next_question or "").strip()
        self._record_coverage_question(session, decision)
        patient_message = f"{acknowledgement} {question}".strip()
        self._append_assistant_turn(session, patient_message)
        self._merge_safety(session, decision.review_required, decision.safety_flags)
        return BaselineTurnResult(
            session_id=session_id,
            status="question",
            patient_message=patient_message,
            next_question=question,
            review_required=session.review_required,
            safety_flags=session.safety_flags,
            patient_turn_count=session.patient_turn_count,
            measurement_turn_count=session.measurement_turn_count,
            correction_questions_asked=session.correction_questions_asked,
            is_new_patient=session.is_new_patient,
            model=self.settings.llm_model,
        )

    @staticmethod
    def _record_coverage_question(
        session: BaselineSession,
        decision: BaselineModelDecision,
    ) -> None:
        target_ids = BaselineInterviewEngine._target_ids_for_decision(
            session, decision
        )
        if not target_ids:
            return
        session.coverage_audit_log.append({
            "patient_turn_count": session.patient_turn_count,
            "asked_question": decision.next_question,
            "asked_target_ids": target_ids,
            "asked_atom_keys": list(dict.fromkeys(
                BaselineInterviewEngine._atom_key(session.coverage_state[i]) for i in target_ids)),
        })
        session.last_question_target_id = decision.next_target_id or target_ids[0]
        counted_atoms: set[str] = set()
        for target_id in target_ids:
            session.coverage_question_attempts[target_id] = (
                session.coverage_question_attempts.get(target_id, 0) + 1
            )
            atom_key = BaselineInterviewEngine._atom_key(
                session.coverage_state[target_id]
            )
            if atom_key in counted_atoms:
                continue
            counted_atoms.add(atom_key)
            session.coverage_atom_attempts[atom_key] = (
                session.coverage_atom_attempts.get(atom_key, 0) + 1
            )

    @staticmethod
    def _neutralize_optional_prefaces(
        session: BaselineSession, decision: BaselineModelDecision
    ) -> None:
        """Drop nonessential advice/reassurance, never a clinical question or alert.

        This is a narrow presentation safeguard, not a medical keyword rule.
        Facts/status/source refs are untouched, and P0 safety instructions are
        outside this ordinary-intake presentation filter.
        """
        if decision.action != BaselineAction.ASK:
            return
        ids = BaselineInterviewEngine._target_ids_for_decision(session, decision)
        if any(session.coverage_state[i].priority == CoveragePriority.P0 for i in ids):
            return
        marker = re.compile(
            r"\breassur\w*\b|\b(?:good|glad|great)\b.*\b(?:hear|see|know|absent)\b"
            r"|\bsensible\b|\byou should\b|\bi (?:recommend|suggest)\b"
            r"|\bkeep\b.*\b(?:doing|taking|drinking|using|sipping|resting)\b"
            r"|\bcontinue (?:to )?(?:take|taking|drink|drinking|sip|sipping|use|using|rest|resting)\b",
            re.IGNORECASE)
        removed = []
        if decision.acknowledgement and marker.search(decision.acknowledgement):
            removed.append(decision.acknowledgement)
            decision.acknowledgement = None
        question = decision.next_question or ''
        if '?' in question:
            pieces = re.split(r'(?<=[.!])\s+', question)
            kept = []
            for index, piece in enumerate(pieces):
                if index < len(pieces)-1 and '?' not in piece and marker.search(piece):
                    removed.append(piece)
                else:
                    kept.append(piece)
            decision.next_question = ' '.join(kept)
        if removed:
            session.coverage_audit_log.append(dict(
                patient_turn_count=session.patient_turn_count,
                optional_prefaces_removed=removed,
                reason='Ordinary intake must not add advice or reassurance.',
                clinical_questions_and_facts_changed=False))

    def _enforce_initial_symptom_description(
        self, session: BaselineSession, decision: BaselineModelDecision
    ) -> BaselineModelDecision:
        """Describe an active symptom before questions premised on a guessed quality.

        This is a single opening-description gate, not a rigid CLITAA sequence.
        Safety, already supplied descriptions and symptom-free visits bypass it.
        """
        if (session.phase != SessionPhase.INTERVIEW or decision.action != BaselineAction.ASK
                or decision.symptom_assessment_applicable is not True):
            return decision
        target = session.coverage_state.get('current_problem_character')
        if (target is None or target.status not in {CoverageStatus.PENDING, CoverageStatus.PARTIAL}
                or target.target_id in session.locked_coverage_targets
                or self.engine._atom_key(target) in session.locked_coverage_atoms):
            return decision
        ids = self.engine._target_ids_for_decision(session, decision)
        if any(session.coverage_state[i].priority == CoveragePriority.P0 for i in ids):
            return decision
        if any(self.engine._atom_key(session.coverage_state[i]) == self.engine._atom_key(target)
               for i in ids):
            return decision
        return self._replace_with_blocker_question(
            session, decision, target.target_id,
            'A neutral primary-symptom description was requested before assuming its quality.')

    def _enforce_question_burden(
        self, session: BaselineSession, decision: BaselineModelDecision
    ) -> BaselineModelDecision:
        """An invalid oversized grouping gets one focused question, not truncation."""
        if decision.action != BaselineAction.ASK:
            return decision
        ids = self.engine._target_ids_for_decision(session, decision)
        atoms = {self.engine._atom_key(session.coverage_state[i]) for i in ids}
        if len(atoms) <= 2:
            return decision
        return self._replace_with_blocker_question(
            session, decision, ids[0],
            'An oversized grouping was replaced by one focused information goal.')

    def _enforce_attempt_limit_selection(
        self, session: BaselineSession, decision: BaselineModelDecision
    ) -> BaselineModelDecision:
        if session.phase == SessionPhase.CORRECTION:
            return decision
        if decision.action not in {
            BaselineAction.ASK,
            BaselineAction.REQUEST_MEASUREMENT,
        }:
            return decision
        target_ids = self.engine._target_ids_for_decision(session, decision)
        if decision.action == BaselineAction.REQUEST_MEASUREMENT and not target_ids:
            return decision
        terminal = {CoverageStatus.KNOWN, CoverageStatus.DENIED, CoverageStatus.UNKNOWN,
                    CoverageStatus.REFUSED, CoverageStatus.NOT_APPLICABLE}
        locked_ids = [
            target_id
            for target_id in target_ids
            if target_id in session.locked_coverage_targets
            or self.engine._atom_key(session.coverage_state[target_id])
            in session.locked_coverage_atoms
            or session.coverage_state[target_id].status in terminal
        ]
        if target_ids and not locked_ids:
            decision.asked_target_ids = target_ids
            return decision
        if target_ids and decision.next_target_id not in locked_ids:
            remaining_ids = [
                target_id for target_id in target_ids if target_id not in locked_ids
            ]
            decision.asked_target_ids = remaining_ids
            if (
                decision.action == BaselineAction.ASK
                and decision.next_target_id in session.coverage_state
            ):
                decision.next_question = self._render_blocker_question(
                    session, session.coverage_state[decision.next_target_id])
                decision.generation_warnings.append(
                    "Locked secondary atoms were removed from a grouped question."
                )
            return decision
        blockers = self.engine.coverage_blockers(session)
        if blockers:
            return self._replace_with_blocker_question(
                session,
                decision,
                blockers[0],
                "The selected target was locked after two focused attempts; "
                "the interview moved to a different unresolved target.",
            )
        decision.action = BaselineAction.PRESENT_SUMMARY
        decision.acknowledgement = None
        decision.next_question = None
        decision.device_request = None
        decision.next_target_id = None
        decision.asked_target_ids = []
        decision.generation_warnings.append(
            "Routine questioning ended because all remaining unresolved targets "
            "had reached the two-attempt limit."
        )
        return decision

    @staticmethod
    def _attempt_aware_acknowledgement(
        session: BaselineSession,
        target_id: str | None,
        default: str,
    ) -> str:
        """Keep fallback re-asks direct instead of injecting a stock explanation."""
        if default == "Thank you. I need one more detail.":
            default = ""
        if not target_id:
            return default
        target = session.coverage_state.get(target_id)
        if target is None:
            return default
        atom_attempts = session.coverage_atom_attempts.get(
            BaselineInterviewEngine._atom_key(target),
            session.coverage_question_attempts.get(target_id, 0),
        )
        if atom_attempts != 1:
            return default
        return ""

    def _enforce_second_attempt_explanation(
        self,
        session: BaselineSession,
        decision: BaselineModelDecision,
    ) -> BaselineModelDecision:
        if decision.action != BaselineAction.ASK or not decision.next_target_id:
            return decision
        target = session.coverage_state.get(decision.next_target_id)
        if target is None:
            return decision
        if session.coverage_atom_attempts.get(self.engine._atom_key(target), 0) != 1:
            return decision
        # Preserve contextual explanations, but suppress retired boilerplate.
        acknowledgement = (decision.acknowledgement or "").replace("’", "'").strip()
        if acknowledgement in {
            "I'd like to ask this once more because the detail helps the clinician understand the current problem.",
            "I'd like to check this once more because it helps the clinician rule out an urgent warning sign.",
        }:
            decision.acknowledgement = None
        return decision

    def _enforce_closeout_priority(
        self, session: BaselineSession, decision: BaselineModelDecision
    ) -> BaselineModelDecision:
        """Use the last ten turns for core completion, then background closeout."""
        if session.phase != SessionPhase.INTERVIEW:
            return decision
        remaining = self.settings.baseline_max_turns - session.patient_turn_count
        if remaining > 10 or remaining <= 0:
            return decision
        blockers = self.engine.coverage_blockers(session)
        if not blockers:
            return decision
        p0 = [
            target_id
            for target_id in blockers
            if session.coverage_state[target_id].priority == CoveragePriority.P0
        ]
        final_id = "final_additional_concerns"
        if remaining == 1 and not p0:
            for target_id in blockers:
                if target_id == final_id:
                    continue
                session.locked_coverage_targets.add(target_id)
                target = session.coverage_state[target_id]
                if target.status == CoverageStatus.PENDING:
                    target.status = CoverageStatus.UNKNOWN
                    target.value_summary = (
                        "Not obtained before closeout; preserve for clinician follow-up."
                    )
            final_target = session.coverage_state.get(final_id)
            if final_target and final_target.status in {
                CoverageStatus.PENDING,
                CoverageStatus.PARTIAL,
                CoverageStatus.CONFLICTING,
            }:
                return self._replace_with_blocker_question(
                    session,
                    decision,
                    final_id,
                    "The last routine turn was reserved for final concerns.",
                )
            return decision
        unasked_p1 = [
            target_id
            for target_id in blockers
            if target_id != final_id
            and session.coverage_state[target_id].priority == CoveragePriority.P1
            and session.coverage_question_attempts.get(target_id, 0) == 0
        ]
        if remaining > 5:
            candidates = p0 or unasked_p1 or [
                target_id
                for target_id in blockers
                if target_id != final_id
                and session.coverage_state[target_id].priority == CoveragePriority.P1
            ]
            if candidates and decision.next_target_id not in candidates:
                return self._replace_with_blocker_question(
                    session,
                    decision,
                    candidates[0],
                    "The pre-closeout window prioritized unresolved P0/P1 information.",
                )
            return decision
        desired = (p0 or unasked_p1 or blockers)[0]
        if decision.next_target_id == desired:
            return decision
        return self._replace_with_blocker_question(
            session,
            decision,
            desired,
            "Closeout prioritized unresolved safety or an untouched required target.",
        )

    @staticmethod
    def _resolve_final_concerns_at_turn_limit(session: BaselineSession) -> None:
        if session.last_question_target_id != "final_additional_concerns":
            return
        target = session.coverage_state.get("final_additional_concerns")
        if target is None or target.status not in {
            CoverageStatus.PENDING,
            CoverageStatus.PARTIAL,
            CoverageStatus.CONFLICTING,
        }:
            return
        patient_turn = next(
            (
                turn
                for turn in reversed(session.transcript)
                if turn.get("speaker") == "patient"
            ),
            None,
        )
        if not patient_turn:
            return
        text = str(patient_turn.get("text") or "").strip()
        disposition = BaselineInterviewEngine._explicit_final_response(text)
        if disposition == 'refused':
            status = CoverageStatus.REFUSED
        elif disposition == 'no_additional_concerns':
            status = CoverageStatus.DENIED
        else:
            status = CoverageStatus.UNKNOWN
        target.status = status
        target.value_summary = text + (
            ' [Closeout not explicitly confirmed before the turn limit.]'
            if status == CoverageStatus.UNKNOWN else '')
        turn_id = patient_turn.get("turn_id")
        if turn_id:
            target.source_turn_ids = list(
                dict.fromkeys(target.source_turn_ids + [str(turn_id)])
            )
        session.locked_coverage_targets.discard(target.target_id)

    # 功能：把最后补充问题保持在常规问诊末尾，先处理其他重要未完成目标。
    def _enforce_final_concerns_order(
        self,
        session: BaselineSession,
        decision: BaselineModelDecision,
    ) -> BaselineModelDecision:
        """Keep the additional-concerns question as the final routine target."""
        if session.phase != SessionPhase.INTERVIEW:
            return decision
        final_target = session.coverage_state.get("final_additional_concerns")
        if final_target is None:
            return decision
        other_blockers = [
            target_id
            for target_id in self.engine.coverage_blockers(session)
            if target_id != "final_additional_concerns"
        ]
        final_is_resolved = final_target.status in {
            CoverageStatus.KNOWN,
            CoverageStatus.DENIED,
            CoverageStatus.REFUSED,
            CoverageStatus.UNKNOWN,
            CoverageStatus.NOT_APPLICABLE,
        }
        asks_final = (
            decision.action == BaselineAction.ASK
            and (
                decision.next_target_id == "final_additional_concerns"
                or self._looks_like_final_concerns_question(decision.next_question)
            )
        )

        if asks_final and other_blockers:
            return self._replace_with_blocker_question(
                session,
                decision,
                other_blockers[0],
                "The final additional-concerns question was deferred until all "
                "other required targets are resolved.",
            )

        if final_is_resolved and decision.action in {
            BaselineAction.ASK,
            BaselineAction.REQUEST_MEASUREMENT,
        }:
            if not other_blockers:
                decision.action = BaselineAction.PRESENT_SUMMARY
                decision.acknowledgement = None
                decision.next_question = None
                decision.device_request = None
                decision.next_target_id = None
                decision.generation_warnings.append(
                    "Routine questioning was closed after the final additional-"
                    "concerns target was resolved."
                )
            elif decision.next_target_id not in other_blockers:
                return self._replace_with_blocker_question(
                    session,
                    decision,
                    other_blockers[0],
                    "A resolved final additional-concerns target cannot be followed "
                    "by optional or unrelated routine questioning.",
                )
        return decision

    # 功能：识别最后补充问题的常见表达，协助约束提问顺序。
    @staticmethod
    def _looks_like_final_concerns_question(question: str | None) -> bool:
        normalized = re.sub(r"[^a-z0-9 ]+", " ", (question or "").lower())
        normalized = " ".join(normalized.split())
        return bool(
            re.search(
                r"\b(?:anything|something|any other|other)\b.*\b"
                r"(?:else|concern|clinician|doctor|know|add)\b",
                normalized,
            )
        )

    # 功能：用最高优先级未完成目标替换不合时宜的模型问题。
    def _replace_with_blocker_question(
        self,
        session: BaselineSession,
        decision: BaselineModelDecision,
        target_id: str,
        warning: str,
    ) -> BaselineModelDecision:
        target = session.coverage_state[target_id]
        decision.action = BaselineAction.ASK
        decision.acknowledgement = BaselineInterviewService._attempt_aware_acknowledgement(
            session,
            target_id,
            "Thank you. I need one more detail.",
        )
        decision.next_question = self._render_blocker_question(session, target)
        decision.device_request = None
        decision.next_target_id = target_id
        decision.asked_target_ids = [target_id]
        session.last_question_target_id = target_id
        decision.generation_warnings.append(warning)
        return decision

    def _render_blocker_question(self, session: BaselineSession, target: CoverageTarget, *, allow_model: bool = True) -> str:
        formatter = getattr(self.engine, "word_coverage_question", None)
        # Some embedded/test engines expose the engine class rather than an
        # instance. Their pure-state paths must not initiate model calls.
        if allow_model and callable(formatter) and not isinstance(self.engine, type):
            return formatter(session, target)
        hint = target.question_hint.strip()
        return hint if hint.endswith("?") else "What other health history would you like the clinician to know?"

    # 功能：保存当前总结及质量标志，进入等待患者确认阶段。
    def _present_summary(
        self,
        session_id: str,
        session: BaselineSession,
        summary: BaselineClinicianSummary | None,
        review_required: bool,
        safety_flags: list[str],
        *,
        summary_trigger: str,
        summary_fallback_used: bool = False,
        summary_generation_warnings: list[str] | None = None,
    ) -> BaselineTurnResult:
        if summary is None:
            raise RuntimeError("The model did not return a summary.")
        session.current_summary = summary
        session.summary_trigger = summary_trigger
        session.summary_fallback_used = summary_fallback_used
        session.summary_generation_warnings = list(
            summary_generation_warnings or []
        )
        session.phase = SessionPhase.CONFIRMATION
        self._merge_safety(
            session,
            review_required,
            safety_flags + summary.safety_flags,
        )
        patient_message = (
            "Thank you for sharing this information. Here is the summary I have recorded:\n\n"
            f"{summary.patient_facing_summary}\n\n"
            "Please check it carefully. Is everything accurate? You can correct or add "
            "anything that is missing."
        )
        self._append_assistant_turn(session, patient_message)
        return BaselineTurnResult(
            session_id=session_id,
            status="confirmation",
            patient_message=patient_message,
            patient_summary=summary.patient_facing_summary,
            clinician_summary=summary,
            patient_confirmation_required=True,
            summary_trigger=summary_trigger,
            summary_fallback_used=session.summary_fallback_used,
            summary_generation_warnings=session.summary_generation_warnings,
            review_required=session.review_required,
            safety_flags=session.safety_flags,
            patient_turn_count=session.patient_turn_count,
            measurement_turn_count=session.measurement_turn_count,
            correction_questions_asked=session.correction_questions_asked,
            is_new_patient=session.is_new_patient,
            model=self.settings.llm_model,
        )

    # 功能：递增患者轮次并追加原始回答，生成内部证据编号。
    @staticmethod
    def _append_patient_turn(session: BaselineSession, message: str) -> None:
        session.patient_turn_count += 1
        session.transcript.append(
            {
                "turn_id": f"P{session.patient_turn_count}",
                "speaker": "patient",
                "text": message,
            }
        )

    # 功能：追加带内部轮次编号的助手发言，保留对话先后关系。
    @staticmethod
    def _append_assistant_turn(session: BaselineSession, message: str) -> None:
        session.transcript.append(
            {
                "turn_id": f"A{session.patient_turn_count}",
                "speaker": "assistant",
                "text": message,
            }
        )

    # 功能：追加设备测量和安全检查记录，保留原值而不覆盖既有读数。
    @staticmethod
    def _append_measurement_turn(
        session: BaselineSession,
        measurement: DeviceMeasurementInput,
        assessment: SafetyAssessment | None = None,
    ) -> None:
        previous = next((turn for turn in reversed(session.transcript)
                         if turn.get("speaker") == "device" and turn.get("device") == measurement.device.value), None)
        repeat_of = (previous["turn_id"] if previous and
                     (previous.get("safety_assessment") or {}).get("action") == "repeat" else None)
        session.measurement_turn_count += 1
        session.transcript.append(
            {
                "turn_id": f"M{session.measurement_turn_count}",
                "speaker": "device",
                "device": measurement.device.value,
                "repeat_of_turn_id": repeat_of,
                "measurements": measurement.measurements,
                "measured_at": measurement.measured_at,
                "quality_status": measurement.quality_status,
                "safety_assessment": (
                    {
                        "action": assessment.action.value,
                        "findings": [
                            finding.as_dict() for finding in assessment.findings
                        ],
                    }
                    if assessment
                    else None
                ),
            }
        )

    # 功能：读取背景中的初诊标记，不从缺失病史推断患者类型。
    @staticmethod
    def _context_indicates_new_patient(context: dict[str, Any]) -> bool:
        value = context.get("is_new_patient", context.get("first_jano_visit", False))
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"yes", "true", "1", "new"}
        return False

    # 功能：合并会话风险提示并更新人工核对标志，不重复堆积相同说明。
    @staticmethod
    def _merge_safety(
        session: BaselineSession, review_required: bool, safety_flags: list[str]
    ) -> None:
        session.safety_flags = list(dict.fromkeys(session.safety_flags + safety_flags))
        session.review_required = (
            session.review_required or review_required or bool(session.safety_flags)
        )

    # 功能：识别原对话流程中的明确确认文字，不把一般回答视为确认。
    @staticmethod
    def _is_confirmation(message: str) -> bool:
        normalized = re.sub(r"[^a-z0-9' ]+", " ", message.lower())
        normalized = " ".join(normalized.split())
        # Phrases such as "nothing else to add" are confirmations, whereas
        # "one more thing to add" or "a couple of things I should add" are
        # corrections. Remove only the explicit no-change forms before looking
        # for correction language.
        correction_scan = re.sub(
            r"\b(?:nothing|nothing else|no more) to add\b",
            " ",
            normalized,
        )
        # Do not accept a sentence that confirms only the remainder while also
        # supplying a correction, e.g. "everything else is correct, except...".
        correction_markers = (
            r"\b(?:except|but|however|actually|incorrect|not correct|not accurate|"
            r"needs? changing|needs? correcting|correction|change|correct the|"
            r"add|adding|missing|forgot|left out)\b"
        )
        if re.search(correction_markers, correction_scan):
            return False
        confirmations = {
            "yes",
            "yes correct",
            "yes that's correct",
            "yes that is correct",
            "yes this is correct",
            "yes the summary is correct",
            "yes everything is correct",
            "that's correct",
            "that is correct",
            "this is correct",
            "correct",
            "accurate",
            "yes it's accurate",
            "yes it is accurate",
            "looks correct",
            "looks accurate",
            "that's right",
            "that is right",
            "yes that's right",
            "yes that is right",
            "everything is correct",
            "everything is accurate",
            "all correct",
            "all accurate",
            "it's all correct",
            "it is all correct",
            "it's all accurate",
            "it is all accurate",
            "confirmed",
            "no changes",
            "no corrections",
            "ok",
            "okay",
        }
        if normalized in confirmations:
            return True
        confirmation_phrase = (
            r"\b(?:that(?:'s| is)|it(?:'s| is)|this(?: is)|"
            r"everything(?: is)?|all(?: is)?|the summary(?: is)?) "
            r"(?:all )?(?:correct|accurate|right)\b"
        )
        return bool(re.search(confirmation_phrase, normalized))
