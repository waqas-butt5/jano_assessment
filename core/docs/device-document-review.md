# Device Requirements and HTTP Contract Review

This review compares the existing documents with the original interview engine and the HTTP device extension. For this implementation, the existing project documents are the reference set, following the user instruction to use the documents already found.

## Source documents

- User-supplied `Desktop/服务端与AI端数据接口约定.docx`, sections 5.3 and 6.1.
- User-supplied `Desktop/Backend and AI Service API Specification.docx`, equivalent sections.
- `testing/batch/docs/from_monica/measurement/Medical devices and remeasure rule.docx`.
- `testing/batch/docs/from_monica/measurement/Adult Patient Clinical Measurement Triggers, Validation & Safety Escalation Protocol.docx`.
- `testing/batch/docs/from_monica/Clinical AI Expected Outputs, Inputs & Performance Evaluation.docx`.
- `testing/batch/docs/from_Armand/Patient_Data_Access_Guide.docx`.

## Confirmed scope

The available-device list now includes blood pressure monitor, pulse oximeter, thermometer, stadiometer, weighing scale, stethoscope, spirometer, and otoscope. Stethoscope, spirometer, and otoscope are conditional rather than mandatory.

The supplied HTTP specifications permit seven numeric metrics representing only the first five device types. They require numeric completed values and enumerate six physical units. Consequently, full engine device support needs an explicit HTTP contract extension; the old transport documents do not already define the missing text-report fields.

## Requirement and implementation mapping

| Requirement | Source | HTTP representation |
| --- | --- | --- |
| Preserve existing numeric measurements and units | HTTP specifications, measurement input tables | Existing seven metrics retain numeric validation |
| Support conditional stethoscope requests | Device document and original engine | `stethoscope_capture_status` only in AI context; backend retains audio and storage reference |
| Preserve physician interpretation | Adult clinical measurement table | Physician-documented findings enter the consultation/medical record outside the intake-model capture-status call |
| Support conditional spirometer requests | Device document and original engine | `spirometry`, original report with `unit=text`; retain embedded numeric names and units |
| Support conditional otoscope capture | Updated workflow | `otoscope_capture_status` only in AI context; backend retains image/video and storage reference |
| Keep original measurements and repeat links | HTTP specifications and device repeat rule | Existing IDs, timestamps, source, and repeat linkage remain |
| Do not invent uncaptured findings | Expected outputs document, Objective example | Only submitted/case-supported findings enter objective data |
| Keep raw media outside AI context | Updated workflow | Backend stores media; AI receives capture status only |

The field names `stethoscope_capture_status`, `otoscope_capture_status`, `spirometry`, and the transport unit `text` are API extension design choices. They are not quoted field definitions from the supplied Word documents. Any later document defining more specific structured fields should be reconciled through a versioned contract update.

Spirometry transport does not introduce new diagnostic thresholds. Existing engine behavior is retained. Accepted input quality refers to recording/validation, not proof of normal clinical findings.

## Differences requiring tracking

- The adult clinical measurement table also includes an otoscope. It is now supported as a conditional capture workflow: the backend stores the image/video for physician review, while the intake AI receives only capture status and never the media or storage reference.
- The old backend vital-record schema and the new current-visit device payload are separate concerns. Supporting text in current-visit measurement submissions does not define a new historical SQL table or rewrite the backend schema.
- The documents do not specify a final HTTP schema for spirometry submetrics or distinct lung/heart record fields. The current implementation preserves raw reported values rather than deriving or normalizing clinical results.
