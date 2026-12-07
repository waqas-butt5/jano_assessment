# Production Core

This is the complete runtime directory for the HTTP API and AI interview engine. It can be deployed without the optional `demo/`, `tests/`, `model_profiles/` or root documentation directories.

## Runtime files

| Path | Responsibility |
| --- | --- |
| `app/main.py` | HTTP routes, authentication, request IDs, and application lifecycle |
| `app/config.py` | Service configuration from this directory's `.env` |
| `app/contract.py`, `contracts/openapi.json` | Contract validation and English error responses |
| `app/service.py` | Consultation state transitions and idempotency |
| `app/interview_engine.py` | Adapt the reused interview flow to the HTTP contract |
| `app/summary_mapping.py` | Map model summary facts to verifiable API evidence |
| `app/backend.py` | Retrieve backend context and send notifications |
| `app/storage.py` | Store conversation state, input history, and notification outbox |
| `app/concurrency.py` | Per-consultation locks and provider capacity limits |
| `app/worker.py` | Summary generation and notification delivery/retry |
| `app/engine.py` | UUID and evidence-reference utilities |
| `interview/baseline_interview.py` | Reused interview decisions, coverage memory, and summaries |
| `interview/clinical_safety.py` | Reused symptom and measurement safety checks |
| `interview/complaint_protocol_retriever.py` | Reused complaint guidance retrieval |
| `interview/llm.py`, `interview/config.py` | Reused provider clients and model settings |
| `interview/prompts/`, `interview/clinical_rules/` | Only resources needed by the production engine |
| `interview/UPSTREAM.json` | Original source hashes for the reused production files |

The reused code retains its filenames and the `prompts/` and `clinical_rules/` resource layout. Relative imports between reused engine modules remain intact. The API adapter is outside the reused code directory.

## Start

From the parent of `core/`:

```bash
python -m pip install -r core/requirements.txt
python -m uvicorn core.app.main:create_app --factory --host 127.0.0.1 --port 8000 --workers 1
```

Configuration: `core/.env`. If creating a fresh installation, copy `core/.env.example` to `core/.env` and fill in the required model and backend settings. Model API credentials and service authentication tokens have separate purposes.

The factory always uses the real interview engine unless an engine object is explicitly injected. `DEMO_MODE` and `ENABLE_TEST_UI` are consumed by the optional test application only; they do not activate testing code in this production factory.

## Endpoints

- `POST /v1/consultations`
- `POST /v1/consultations/{consultation_id}/messages`
- `POST /v1/consultations/{consultation_id}/measurements`
- `GET /v1/consultations/{consultation_id}/status`
- `POST /v1/consultations/{consultation_id}/summary-confirmations`
- `POST /v1/consultations/{consultation_id}/close`
- `GET /health`, `/docs`, `/openapi.json`

Context is restored from local persisted state for every model turn. Age, sex, and authorized records come from the backend. Summary generation and notification delivery run in background tasks. Backend notifications retain their IDs and sequence numbers across retries.

`LOCAL_TEST_NO_AUTH` defaults to false. The local testing launcher enables it for loopback connections only. Request tracing and idempotency remain required.

## Observability

`app/observability.py` owns structured rotating JSON logs and process-local consultation activity tracking. `GET /v1/consultations/{consultation_id}/runtime` reports live work, including queued requests, backend context fetching, model calls, summary generation, and notification delivery. It uses the normal API authentication policy.

See [Operational logs and model context](docs/observability-and-context.md). Logs default to `core/logs/service_YYYY-MM-DD_HH-MM-SS-microseconds-pid.jsonl`; they exclude patient text, credentials, records, and prompts.

## Devices

The HTTP adapter supports the seven original engine devices plus staff-assisted otoscopy. Stethoscope findings, otoscopy findings and spirometry reports use nonblank text values; the existing seven numeric metrics retain their original types and units. The complete mapping, submission examples, and source-document review are in [device-measurements.md](docs/device-measurements.md).

## Escalation handoff summaries

L3/L4 escalation stops routine intake, persists the alert immediately, and queues an asynchronous S/O handoff summary. Generation failures remain retryable after restart. Summary publication never changes `escalated` or requires patient confirmation; it does not generate internal differential hypotheses.

OpenAPI `1.0.0-draft.25` sends patient display text over `summary-previews` and accepts raw patient feedback through `summary-confirmations`. Routine confirmation and L3/L4 handoff both deliver the prepared S/O and physician-readable text over `physician_summary`. L3/L4 notices carry `completion_reason=safety_escalation` and `confirmation_status=not_required`. The alert is sent independently as soon as it is detected.

Missing baseline readings open a measurement task before chief-concern collection.
When repeats are also needed, one task includes both groups; its optional
`repeat_measurement_ids` maps only repeats to original reading IDs. The same
`/measurements` endpoint accepts them together, with null repeat links for first-time
readings. Chat, explicit refusal and partial submission remain supported. See
[Device measurements](docs/device-measurements.md) for submission rules.

## Adult BP confirmation and pregnancy screening

The agreed adult repeat-BP L2/L3 mapping and early pregnancy-status question are implemented. See [Blood pressure workflow](docs/blood-pressure-workflow.md) for the optional background fields in OpenAPI draft.15, exact scope, and tests.

## Pediatric BP reference

Ages1–12 now use the published AAP2017 age/sex/height reference tables for single-reading classification. See [Pediatric BP reference](docs/pediatric-blood-pressure.md) for missing-input handling, exact/bracketed height lookup, provenance and limitations. The clinical reading category is separate from platform L2/L3; automatic pediatric Stage2-to-L3 mapping is not enabled pending confirmation.

The complete one-call patient context now includes clinical document text and source references. See [Context integration](docs/context-integration.md) and the validated [response example](contracts/examples/context-response.json). OpenAPI draft.16 emits Context 2.2-draft.1 and accepts legacy 2.1-draft.1.

## Decisions effective 26 November 2026

OpenAPI draft.17 accepts Context 2.3-draft.1 with optional current baseline readings in `initial_measurements`; it continues accepting older Context packages. Supplied readings are checked before dialogue-model calls, while absent or incomplete readings neither block intake nor cause the AI to request routine remeasurement. See [Context integration](docs/context-integration.md). Stethoscope/otoscope examinations use capture status for physician review and never trigger AI alerts from media or findings; patient symptom screening continues independently. See [Device measurements](docs/device-measurements.md).


## Integration effective 27 November 2026

Known patient demographics remain prerequisites. Baseline measurements are optional: missing or incomplete readings do not block intake. Supplied readings still undergo safety checks. Structured text safety screening uses model-screen-v3-2026-11-27, retains unconfirmed concerns and continues after two failed screening attempts.
