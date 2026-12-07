# Operational Logs and Model Context

## Logging before this change

Uvicorn access logs reported the HTTP method, URL, and response status in the terminal. There were a few summary-generation and notification-failure messages. These did not provide a complete correlated history of AI activity.

## Structured operational logs

Each service startup creates a separate log file named with its start date and time in Asia/Shanghai. The default layout is `core/logs/service_YYYY-MM-DD_HH-MM-SS-microseconds-pid.jsonl`, with one JSON object per line. Repeated starts on the same day use separate filenames directly inside `core/logs/`. A running service keeps writing to its startup file even after midnight; this groups logs by service run rather than by event date. It rotates at 10,000,000 bytes and keeps five backups. Set `LOG_FILE`, `LOG_MAX_BYTES`, and `LOG_BACKUP_COUNT` in `core/.env` or the environment to change this. Relative log paths resolve inside `core/`. `LOG_FILE` supplies the base directory and filename; the startup date, time, microseconds, and process ID are appended to the filename stem. For example, `LOG_FILE=logs/service.jsonl` produces the layout above. Older log files are retained.

Tracked events include:

- Every request entering the AI application: start, response status, safe error code, application duration, request ID, consultation ID when known, and idempotency replay.
- Consultation state committed by HTTP operations: before/after state and selected action.
- Runtime activities: start, stage changes, completion, or failure.
- Backend context fetch and notification HTTP calls: dependency, status, duration, and safe error type.
- Logical model calls: output schema, duration, and outcome. Provider SDK-internal HTTP retries are aggregated within the logical call; raw wire requests are not logged.
- Front-loaded message alert checks: rule version, matched flag, and finding IDs, without patient text.
- Summary state transitions, discarded stale output, and retry-pending failures.
- Notification delivery acknowledgements and scheduled retries.

POST request IDs are supplied through `X-Request-ID`; other requests get generated IDs unless a valid ID is supplied. Background operations have their own operation IDs and consultation IDs. Failed requests before a valid consultation ID is known have a null consultation ID. Unknown paths are normalized; query parameters are not dumped.

Logs exclude Authorization headers, API keys, request/response bodies, patient descriptions, patient records, full prompts, model answers, and exception text. The normalized route and IDs support troubleshooting without copying clinical content into routine logs. Existing SQLite storage still holds the application state and clinical evidence; these logs are operational metadata, not another clinical transcript store.

Example event:

```json
{
  "timestamp": "2026-11-23T03:00:00+00:00",
  "level": "INFO",
  "event": "http_request_finished",
  "request_id": "11111111-1111-4111-8111-111111111111",
  "consultation_id": "44444444-4444-4444-8444-444444444444",
  "method": "POST",
  "route": "/v1/consultations/{consultation_id}/messages",
  "http_status": 200,
  "error_code": null,
  "duration_ms": 1260.5,
  "consultation_status": "interviewing",
  "idempotency_replay": false
}
```

Follow the selected run file with `tail -f core/logs/service_YYYY-MM-DD_HH-MM-SS-microseconds-pid.jsonl`. Filter all runs for a consultation using `rg 'YOUR_CONSULTATION_ID' core/logs/`. Size-based rotation appends `.1`, `.2`, etc. to the same run filename. Event timestamps remain UTC; startup filenames use Asia/Shanghai.

## Live AI service status

The existing `GET /v1/consultations/{consultation_id}/status` continues returning the agreed persisted business state. It does not change during a model call until the next state is committed.

The additional authenticated endpoint `GET /v1/consultations/{consultation_id}/runtime` exposes live process-local activity without changing the original status response:

```json
{
  "consultation_id": "44444444-4444-4444-8444-444444444444",
  "consultation_status": "interviewing",
  "pending_notifications": 0,
  "ai_service": {
    "busy": true,
    "active_operations": [{
      "operation_id": "55555555-5555-4555-8555-555555555555",
      "operation": "message",
      "stage": "calling_model",
      "request_id": "11111111-1111-4111-8111-111111111111",
      "started_at": "2026-11-23T03:00:00+00:00"
    }],
    "last_operation": null,
    "scope": "current_process",
    "observed_at": "2026-11-23T03:00:01+00:00"
  }
}
```

The test launcher can bind to a specific machine IP with `--host`; token-free test access is restricted to `LOCAL_TEST_NO_AUTH_HOSTS` (loopback addresses by default).

Stages include `waiting_session_lock`, `processing_request`, `fetching_context`, `checking_alert`, `waiting_model_capacity`, `calling_model`, `processing_model_result`, `generating_summary`, and `delivering_notification`. A demo engine skips stages specific to real model processing. Active creation can be observed as `initializing` before its database state is committed. Unknown inactive consultations return 404.

Runtime activities and their most recent completion result reset when the process restarts. Persisted business states and on-disk log files remain. Several operations may appear at once, for example a notification delivery while a summary is being generated. The current design uses one API process; this endpoint is not a distributed activity registry. `busy` means that an operation is running or queued, not that the service is unhealthy. Idle completed sessions remain queryable.

## How backend records reach the model

1. The caller sends `POST /v1/consultations` with the consultation ID.
2. `app/backend.py` requests `GET /ai/consultations/{consultation_id}/context` from the configured backend, using the backend service token.
3. The response is schema-validated and its consultation ID checked. `app/service.py` stores it in the consultation's `context`.
4. Each message restores a separate `BaselineSession`. `app/interview_engine.py` copies the stored context, adds flattened patient fields, and creates record evidence identifiers.
5. Unavailable or unauthorized historical categories are supplied as empty lists while retaining the availability marker. Records marked `entered_in_error` are excluded. Empty lists do not establish negative medical history.
6. The reused engine serializes a structured payload into `user_prompt`, alongside a separate system prompt. `llm.py` submits these to the model provider. The model does not query the backend directly.

The backend context is fetched at consultation creation and reused from persisted state. It is not refreshed from the backend for every message. New measurements and patient corrections are incorporated through their own API operations.

## Decision context versus summary context

Both payloads contain `patient_context`, including demographics, visit information, availability markers, authorized historical records, `api_record_evidence`, `previous_api_facts`, and `unavailable_measurements`. Flattened `age`, `sex`, and other patient fields are also available at the top of patient_context for the original rules.

Decision calls additionally contain:

- `mode` and `prompt_version`;
- `coverage_state`, which retains gathered information and supporting turn IDs;
- `recent_transcript`, normally the latest 12 transcript entries, configurable through `BASELINE_RECENT_TRANSCRIPT_TURNS`;
- patient turn count and next-target/correction bookkeeping;
- device workflow information;
- active safety flags, applicable safety rules, and retrieved complaint guidance.

Summary calls use `mode=summary_only` and the full `transcript` rather than only the recent window. Corrections carry separate evidence IDs and previous facts are provided for replacement links. The context is included in the model request; it is not an identifier that the provider automatically remembers between requests.

An actual decision-payload example generated by the current adapter and engine is available at `tests/support/model_context.example.json`. All records and patient statements in it are synthetic. Regenerate it with:

```bash
python -m tests.support.show_model_context
```

This command uses a fake model and makes no external model or backend requests. Full real context dumping is not enabled by the operational logging changes.

## Backend Runtime Telemetry

Contract `1.0.0-draft.25` and documentation release `2026-12-01-phase1-r1` describe the Phase I interfaces.

The AI's consultation start, message, measurement, summary confirmation, and close POST responses include a shared `telemetry` object. Raw patient feedback uses `summary-confirmations`; there is no separate `summary-replies` endpoint. Authenticated errors on those routes include telemetry as well. Patient `summary-previews` and urgent `physician_summary` notices include background generation telemetry. On a background notice, `telemetry.request_id` points to the triggering request when available. The notification's own `X-Request-ID` identifies the notification.

| Field | Meaning |
| --- | --- |
| `request_id`, `operation_id` | HTTP request or triggering request, and the individual AI operation. |
| `ai_processing_ms` | AI-side elapsed milliseconds before serializing the response or notice. Background generation is timed separately. |
| `model_used`, `model_calls` | Whether the model client was dispatched and the list of attempts for this operation. Each attempt records the model, provider, prompt hash, queue time, model-client response time, tokens, and outcome. Unreported usage is null. |
| `retry_count`, `fallbacks` | Application-level model retries and the fallback strategies and reason codes used in this operation. |
| `idempotency_replay` | True when the saved business result is returned. The replay measures its own elapsed time and has no repeated model calls. The backend deduplicates retried notices by `event_id`. |
| `versions` | Software build from `AI_SOFTWARE_VERSION`, API version from OpenAPI, and documentation release. The software build is null when unset. |

The complete JSON example is under `RuntimeTelemetry` in [openapi.json](../contracts/openapi.json).
