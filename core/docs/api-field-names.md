# API field naming review

Reviewed on 30 November 2026 against the English and Chinese API specifications
in Docs/from Ling and their identical testing/batch/docs/from Ling copies.
The specification title date is 27 November 2026. This review does not rename
fields or change the transport schema.

## Identifier meanings

| Field | Meaning and location |
| --- | --- |
| consultation_id | Consultation identifier in paths and consultation payloads. |
| patient_id | Backend patient identifier; distinct from consultation_id. |
| question_id / reply_to_question_id | AI question ID / the original question answered; null reply ID for an unsolicited addition. |
| message_id | Original patient message ID in PatientMessage, QuestionAnswer and patient-message alert sources. |
| fact_id / fact_ids | AI-generated structured summary fact ID / references to those facts in subjective statements. Retained by the current specification, Appendix C and D. |
| supersedes_fact_id | Earlier summary fact replaced by a correction; not an earlier patient message. |
| source_refs[].source_id | Generic summary provenance: message_id for patient_message, measurement_id for device/manual measurement, the feedback message_id for patient_correction, or the source record/protocol ID for its kind. |
| alert_sources | Typed original-input references for alerts, per section 9.3. Patient source uses message_id and reply_to_question_id; measurement source uses measurement_id and mearsument_request_id. Do not substitute fact_ids or summary source_refs. |
| measurement_id | Identifier of an individual measurement result. |
| mearsument_request_id | Current published spelling of the measurement task identifier; retained for backend compatibility. Do not silently rename to measurement_request_id. |
| repeat_of_request_id / repeat_of_measurement_id | Previous task / previous reading, respectively. |
| event_id / alert_id | Notification ID / alert ID. Alert receipt event_id echoes alert_id. |
| summary_id / summary_version | Summary identity / revision number. |
| message_id (summary feedback) | Identifies a patient reply to a specific summary revision and links any correction to its source. |
| sequence / last_event_sequence | Business notification sequence / latest assigned sequence; neither is a message or fact identifier. |

A subjective statement references fact_ids, each fact references source_refs,
and a patient_message source_id resolves to the original message_id. One message
can support several facts, and one fact can be supported by several messages.
Replacing every fact_id with message_id would break this relationship and
summary correction history.

## Historical session review

Source: session-3-f3a0f102-a0ca-4611-b33f-195c4b26b89c.json, supplied by the user.
This review contains no patient text.

- All 20 patient message requests satisfy the current PatientMessage schema.
- Context, start request/response, 20 message responses, 23 state snapshots,
  and the summary preview satisfied the contract used for that session.
- All subjective fact_ids resolve to the 25 summary facts. All patient-message
  source_refs resolve to submitted messages. Audit message IDs and answer text
  match the original requests. These summary fact fields are expected.
- The recorded confirmation request used the old `patient_text` field. The current
  confirmation request sends the patient's verbatim feedback in `text` and uses
  `message_id` for audit and correction provenance. The response returns
  `message` for patient display.
- No alert was present in the supplied session, so it does not independently
  demonstrate alert_sources behavior. Current code and section 9.3 use direct
  original-input IDs for alerts.

The current Word specifications describe the text-only patient preview in
section 10, patient feedback in section 11, and structured physician summary
delivery in section 14.
