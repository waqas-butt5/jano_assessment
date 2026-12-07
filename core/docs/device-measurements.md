# Device Measurements

The HTTP interface supports eight devices. BP, oxygen saturation/pulse, temperature, height and weight are intended to be collected before the AI starts and may be supplied through Context 2.3-draft.1. Missing values do not reject consultation creation: the pre-intake workflow opens a task before chief-concern collection, and patients may decline or report unavailable readings and continue. The ordinary dialogue AI must not repeatedly request those baseline values. Spirometry and physician-review examinations are requested when appropriate.

| Device | Requested metrics | Type | Unit |
| --- | --- | --- | --- |
| blood_pressure_monitor | bp_systolic, bp_diastolic | number | mmHg |
| pulse_oximeter | spo2, heart_rate | number | %, beats/min |
| thermometer | temperature_c | number | °C |
| stadiometer | height_cm | number | cm |
| weighing_scale | weight_kg | number | kg |
| stethoscope | stethoscope_capture_status | capture status | text |
| spirometer | spirometry | original text report | text |
| otoscope | otoscope_capture_status | capture status | text |

Capture status is `completed`, `unavailable`, `declined` or `failed`. Backend stores recordings, images/video and storage references for physician review, outside intake AI context. AI never interprets these media or triggers alerts from their findings. Legacy `stethoscope_finding` and `otoscope_finding` text can still be recorded for review but does not produce clinical grading. Patient-reported symptoms are screened independently.

## Initial measurements and subsequent submissions

The complete [Context response](../contracts/examples/context-response.json) includes `initial_measurements`: `collection_id`, acquisition `outcome`, nullable `failure_reason`, and raw `MeasurementInput` records. A completed collection has exactly one of each seven intended numeric metrics, correct units, zoned timestamps and original IDs. Missing/failed/refused acquisition is explicit. Historical vitals are never substituted.

AI ingests any supplied package once at startup, before any dialogue-model call. Critical readings can immediately return `enter_alert`. Quality-confirmation rules and missing baseline values can return `request_measurement`. Repeats reference the original collection/task and each original measurement ID. Backend submission remains `POST /v1/consultations/{consultation_id}/measurements`, using the legacy-spelled `mearsument_request_id` field. This source field may reference the original Context collection when used in an alert.

## One task for repeat and missing readings (OpenAPI draft.25)

When initial BP needs confirmation and other baseline readings are missing, the
service returns one task containing both groups, without a first/next sequence.
`repeat_of_request_id` identifies the original collection/task;
`repeat_measurement_ids` maps **only** repeated metrics to their exact original
reading IDs. For example, the map may contain `bp_systolic` and `bp_diastolic`
while `metrics` also includes first-time `spo2`, `heart_rate`, `height_cm` and
`weight_kg`.

- Backend posts new readings to the same `/measurements` endpoint and task ID.
- Each repeat uses its assigned ID in `repeat_of_measurement_id`; first-time
  readings use `null`. New measurement IDs and actual timestamps are required.
- `completed` covers every requested metric. For partial results, use
  `not_completed`, explain the missing readings in `failure_reason`, and omit
  blank values. Missing is not zero, refusal or a normal result. Partial submission
  resolves the current task; actual supplied values are checked, and may create a
  new repeat task or an alert when required.
- Patients may send chat to `/messages` or explicitly decline while the task is
  open. Chat explanations retain the task; explicit refusal records `declined`.
  A chat reply saying "done" does not replace backend reading submission.
- Safety assessment distinguishes repeat and first-time readings, even from
  the same device, and checks supplied repeats even in a partial submission.

Clients should use the map for rendering and validation. For persisted legacy
tasks without the map, a non-null parent retains the older all-repeat meaning.
See the [mixed task and submission example](../contracts/examples/mixed-measurement-task.json).

## Quality, repeats and escalation

Validate types, units, provenance and applicable patient profile. For stable noncritical cases, request one quality-controlled repeat when the metric rule indicates possible inaccuracy. Preserve both readings, then use the relevant criteria for L2/L3 and physician review. Two abnormal readings alone do not establish escalation. Existing linked confirmed severe adult BP criteria can produce L3. Unevaluable or unapproved criteria retain physician-review behavior rather than inventing thresholds.

Critical numeric values or concerning patient-reported symptoms initiate the applicable escalation path immediately. L4 alerts use requires_immediate_action=true. Backend activates emergency response and notifies physicians and onsite staff immediately, without waiting for repeats or asynchronous S/O generation. The AI does not itself call a hospital or dispatch responders.

Input does not contain AI-generated `quality`. Original values and repeat links remain in objective summary data. Valid recording quality never means clinically normal. No raw images, video, audio or file URLs are accepted by these measurement endpoints.

## Measurement protocol update 27 November 2026

The email protocols now supply explicit numeric levels. Valid adult and pediatric SpO2 <=92% is L3. Valid adult pulse <40 or >=131 bpm and temperature <=35 or >=40 C is immediate L3, including the first reading; urgent care must not await repetition. Severe-range adult BP retains prompt confirmation then L3. Pregnancy BP >=160 systolic or >=110 diastolic is immediate L4. Urgent infant/newborn temperature alone uses L3; independent emergency signs use the existing L4 symptom paths. A range such as L3-L4 is not converted to its maximum.

Patient-reported emergency symptoms remain screened independently; no numeric L3 or normal reading rules them out. Physician-only otoscope/stethoscope reference tables are not executable AI media grading. Undefined pediatric hypotension or pregnancy marked-hypoxemia cutoffs remain unimplemented rather than invented. All baseline and subsequent measurement submissions use the same numerical rules.
