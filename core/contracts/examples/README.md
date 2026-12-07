# Consultation Context examples

For a combined repeat/first-time task and a partial backend submission, see
[mixed-measurement-task.json](mixed-measurement-task.json). Its two objects satisfy
`MeasurementTask` and `MeasurementSubmission`, respectively; post only the
submission object to `/measurements`, not this illustrative wrapper.

Both examples are synthetic HTTP 200 bodies for GET /ai/consultations/{consultation_id}/context. Both satisfy Context 2.3-draft.1 and the current ordinary-interview startup prerequisites.

- context-response.json: a patient with populated clinical history and documents.
- context-new-patient.json: a first consultation with no recorded history. Empty history is not a reason to omit current demographics or measurements.

## Required known values before ordinary interviewing

| Field | Requirement |
| --- | --- |
| schema_version | Use 2.3-draft.1 for current integrations. |
| generated_at | Zoned generation timestamp. |
| patient.patient_id | Actual patient UUID v4. |
| patient.age | Completed years, integer >= 0, not null. Under one year: 0. |
| patient.sex | F, M, other or not_provided (explicitly not supplied); not unknown/null. |
| patient.pregnancy_status | Required: not_pregnant, pregnant, not_applicable or prefer_not_to_say. Male patients use not_applicable. |
| todays_visit.consultation_id | Must equal the path and start-request consultation ID. |
| consent_recording | Required boolean; this is not a substitute for backend AI-use authorization. |
| initial_measurements | Optional current collection. Omit when unavailable; for incomplete acquisition use not_completed and an explicit failure_reason. Supplied readings are safety-checked. |

The seven current metrics are bp_systolic, bp_diastolic, spo2, heart_rate, temperature_c, height_cm and weight_kg, exactly one each. Each reading requires measurement_id, metric, value, unit, measured_at, device_id, repeat_of_measurement_id and source. Numeric values and zoned timestamps must be real current data; device_id may be null and initial repeat_of_measurement_id is null. Do not fabricate defaults or reuse historical vitals. Example values are synthetic, not clinical targets.

## Required keys that may be empty or null

For an existing patient use todays_visit.visit_type=returning. The backend
consumer accepts follow_up only as a legacy alias and normalizes it to returning.
This is a visit/profile label, not a claim about the reason for the visit.

- as_of and todays_visit.reason may be null. todays_visit.visit_type is a required key; use first for this scenario. todays_visit.ordered_lab_test_ids is a required array and may be [].
- allergies, conditions, medications, family_history, social_history, recent_consultations, lab_results, changes_since_last_visit, follow_ups and documents must be arrays, not null. Use [] when there are no supplied records.
- availability must include all ten category keys. Use not_recorded for genuinely unrecorded history, not_authorized for withheld data, unavailable for acquisition failure, or available when authorized records are supplied. An empty array alone never means a clinical denial.
- initial_measurements.failure_reason is a required key and must be null for completed acquisition.

## Optional patient metadata

age_days, preferred_language, summary, summary_generated_at, created_at and updated_at are optional Patient fields under the schema and allow null. Include actual values when known. age_days is age in days, useful for infants; it is not a month count and is not currently a universal hard-required field. summary and summary_generated_at can be null when no earlier clinical summary exists. A new patient's known registration timestamps should still be supplied accurately.

## Explicit negative allergy history

allergies=[] with availability.allergies=not_recorded means no allergy record is supplied; the AI must not assume the question was asked. If it was asked and no known allergies were reported, supply an explicit record with allergy_id, substance="none known" and status="active", and mark availability.allergies=available.

## Incomplete packages and safety

The Context transport schema can represent incomplete/unknown values and legacy versions. Ordinary interviewing enforces the demographic ConsultationPrerequisites for every version; absent or incomplete measurements do not block startup. Missing prerequisites return HTTP 503, CONTEXT_PREREQUISITES_MISSING, with details.fields and details.issues. Critical readings in a structurally valid Context are checked before this ordinary-interview gate; emergency escalation must not wait for complete noncritical data.

## Pregnancy vocabulary documentation update on 27 November 2026

The bilingual Word specification now defines exactly four choices: not_pregnant (not pregnant), pregnant, not_applicable and prefer_not_to_say. Male patients should use not_applicable in the updated agreement. Prefer not to say is an explicit refusal, not missing data and not proof of nonpregnancy. OpenAPI and runtime validation now accept all four values. Do not silently apply nonpregnant thresholds to a refusal.


## Summary review and physician delivery

- `patient-summary-preview.json` shows the ordinary patient preview body.
- `summary-feedback.json` shows the patient's feedback request and the three possible AI responses.
- `physician-summary-notice.json` shows the outbound physician delivery body without a status field.
- `confirmed-summary.json` shows the read-only physician summary response after ordinary confirmation. L3/L4 summaries are also available with `confirmation_status=not_required` and `confirmed_at=null`.

The ordinary preview body contains patient display text and revision metadata.
The structured S/O and the physician display text arrive through the physician summary interface.
