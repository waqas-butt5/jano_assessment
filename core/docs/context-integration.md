# Consultation Context Integration

Summary provenance for a saved current acquisition failure may use
SourceRef.kind=record, record_table=consultations, source_id=the consultation
UUID, and field_path=interview_data.transcript[index].text. This locates the
AI service's persisted consultation state/audit, not a numeric measurement or
an assumed column in the external backend's SQL table. Consumers should retain
that locator and the consultation audit when resolving such workflow evidence.

For an existing patient, send todays_visit.visit_type=returning, not follow_up.
The latter remains a legacy input alias and is normalized to returning when
ingested, including historical visit labels. first continues to identify a new
patient. Returning does not imply follow-up for the same clinical complaint;
follow_ups records are a separate clinical data category and are unchanged.

The AI fetches `GET /ai/consultations/{consultation_id}/context` once when starting a consultation. The backend resolves the patient, checks caller authorization and consent for AI use, filters/de-identifies the relevant records, and returns one context package. Practitioner specialty is not required. Context is persisted with the consultation and restored for later interview/summary calls; it is not re-fetched every turn.

Current OpenAPI `1.0.0-draft.25` uses Context `2.3-draft.1` for new integrations. Ordinary interviewing requires known age, sex and pregnancy_status. Baseline measurements may be incomplete: missing readings open a pre-intake task rather than rejecting consultation creation. Legacy 2.1/2.2 Context remains structurally readable but cannot bypass demographic prerequisites. Unknown values remain explicit and are never inferred.

Two complete synthetic HTTP 200 bodies are provided: [populated clinical history](../contracts/examples/context-response.json) and [a new patient with no recorded history](../contracts/examples/context-new-patient.json). Both satisfy Context and ConsultationPrerequisites. The [field checklist](../contracts/examples/README.md) separates required known values, required nullable keys, required empty arrays and optional metadata. Both language versions of the API document include the new-patient body in section 4.7.

The ten record categories are allergies, conditions, medications, family_history, social_history, recent_consultations, lab_results, changes_since_last_visit, follow_ups and documents. Each availability value is `available`, `not_recorded`, `not_authorized` or `unavailable`. Only `available` categories enter model context. Empty arrays are not clinical denials; explicit no-known-allergy is a `substance="none known"`, `status="active"` record. Backend defaults follow the data guide: effective current records, current medications, last three visits, selected recent labs, pending follow-ups and relevant documents, newest first.

Documents carry de-identified `extracted_text` and record metadata, never file URLs. No automatic summarization or silent text truncation is introduced. Very large packages still need jointly agreed backend limits; this change does not add an automatic retrieval or chunking service. Document text is clinical evidence and must not be treated as system instructions.

Document and change-event evidence can be cited by summaries through `SourceRef.record_table=documents` or `record_history`. Nested historical vitals and clinician A/P are background, not current measurements or current AI diagnosis/treatment output. Historical transcripts are removed unless that visit explicitly has `consent_recording=true`. The current recording flag does not by itself establish consent to AI use; backend authorization remains responsible for that check. Historical `entered_in_error` rows are excluded from effective model context. Lifecycle status is accepted on historical visits, vitals and documents; table-specific unknown enum values are not invented.

Names, birth dates, contact details, recording/file URLs and other fields marked No by the guide remain excluded. Historical change old/new values use the same permitted-field projections. Unknown fields fail protocol validation. Only the main context GET is wired; this change does not implement the guide's proposed drill-down endpoints.

The mock registration endpoint accepts `background.documents`, background availability overrides, patient summary fields and ordered laboratory test IDs in addition to the existing age, sex, pregnancy and visit fields. This endpoint is a testing tool, not part of the production backend contract.

## Decisions effective 26 November 2026

Context 2.3-draft.1 (OpenAPI draft.17) adds optional `initial_measurements`, an object containing `collection_id`, acquisition `outcome`, nullable `failure_reason`, and original `MeasurementInput` records. The intended pre-intake workflow collects bp_systolic, bp_diastolic, spo2, heart_rate, temperature_c, height_cm and weight_kg before the AI begins. Do not reuse historical `recent_consultations[].vitals` as current values. Sex, completed age and current pregnancy status remain in patient; unknown values remain explicit rather than inferred.

The consultation still starts when the package or individual values are missing, failed, or unavailable. Every supplied value is placed in model context as already known. Before chief-concern collection, the application immediately creates a task and announces missing readings. Staff can submit results through /measurements while the patient can chat through /messages; no agreement text is required to unlock entry. An explicit refusal is recorded as declined without a forced confirmation, preserving existing readings. The ordinary dialogue model must not repeatedly request those values. Supplied readings continue through pre-model safety checks, which may request a repeat or immediate alert.

The trusted backend assigns the original collection UUID. It can be referenced by `repeat_of_request_id` and by the legacy-named `mearsument_request_id` alert-source field when the source is a Context baseline collection. Each repeated reading also references its original `measurement_id`. This lets the same measurement pipeline preserve both baseline and repeat values without inventing a measurement or its source.

If initial readings require repeats while other readings are missing, one task
contains both groups. `repeat_measurement_ids` assigns the original reading ID
per repeated metric only; first-time metrics are not in that map and their
submitted `repeat_of_measurement_id` is null. Staff may submit readings together
through `/measurements` while patients can chat or refuse through `/messages`.
For partial readings use `not_completed`, omit blanks, and state the reason;
supplied repeat readings are still checked. No task sequencing or extra consent
message is required. See [measurement integration details](device-measurements.md).

At start, the service ingests the supplied collection once and persists original measurements. Critical values return `enter_alert` immediately, without waiting for repeat results or patient agreement. A noncritical repeat returns `request_measurement` with patient-visible instructions; the backend submits new IDs/timestamps and repeat links. The page announces checking, then explains any request. Missing baselines are never silently treated as normal. Unavailable readings and explicit refusals are saved with their metric names and sources; the service then presents the fixed chief-concern opening. Setup replies are recorded as B-turns and do not consume the interview-turn budget. Pregnancy status remains preloaded basic information, not an intake question.

The application orchestration layer is the authoritative red-flag gate. It checks each patient message and every supplied measurement before invoking the dialogue model. The model may ask clinically relevant safety-screening questions and can mark information for clinician review, but it cannot independently create a confirmed emergency escalation in the HTTP consultation flow. This prevents the legacy interview-internal safety path from acting as a second escalation authority.

Context 2.3 requires the patient_id, age, sex and pregnancy_status keys. Unknown demographic/safety values remain null/unknown rather than omitted or inferred; legacy patient objects keep their existing optional-field policy.

## Mandatory consultation prerequisites

Ordinary interviewing requires known integer patient.age, patient.sex in F/M/other/not_provided, and an explicit pregnancy_status in not_pregnant/pregnant/not_applicable/prefer_not_to_say. Male patients use not_applicable. Missing or incomplete baseline measurements do not prevent startup; a pre-intake task handles acquisition or refusal before ordinary interviewing, and supplied values undergo safety checks. Missing demographic fields remain explicit errors; the AI never substitutes defaults.

Context still represents incomplete records for safety screening, but legacy versions cannot bypass this startup gate. Missing demographic prerequisites return HTTP 503 with code CONTEXT_PREREQUISITES_MISSING and field paths; correct the backend context and retry. No consultation is persisted on rejection. Critical readings are screened first and can create an escalated consultation with an immediate alert despite missing prerequisites. Complete but abnormal readings can still request a quality repeat. Test clients may omit baseline readings; supplied synthetic readings must be explicitly identified as fixtures.

Prerequisite errors include `error.details.fields` (all affected logical field paths) and `error.details.issues` (objects with `field` and `reason`). Reasons include missing, unknown, invalid, duplicate, invalid_unit and not_completed. Measurement paths use metric names, for example initial_measurements.measurements.spo2, rather than array indexes. Original patient values are never included in these errors.

## Pregnancy vocabulary documentation update on 27 November 2026

The bilingual Word document adds not_applicable (required for male patients under the updated agreement) and prefer_not_to_say (explicit refusal), alongside not_pregnant and pregnant; postpartum is removed from the updated agreement. These four values are accepted by OpenAPI and runtime startup validation. Refusal must not be interpreted as nonpregnancy, non-applicability or a blank answer.

Explicit source sex_assigned_at_birth="not provided" maps to patient.sex="not_provided". It is an allowed explicit response, not a missing value or an inferred sex. Sex-specific measurement references remain not evaluable when the required biological sex is unavailable.

The API also accepts the remote integration spelling `not provided` for sex, alongside `not_provided`; both mean explicitly unspecified sex and never imply M/F.
