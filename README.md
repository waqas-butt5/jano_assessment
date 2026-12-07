# Jano Phase I — AI intake service

An integration-ready **English text** intake service that collects patient facts
before clinician review, without diagnosis or treatment advice. Internal top-3
diagnosis generation is disabled by default. The current setting is a **Jano
booth with onsite staff**, not a patient assumed to own devices at home.

## Project layout

| Directory | Purpose | Needed in production |
|---|---|---|
| `core/` | HTTP API, interview engine, prompts, rules, contracts and integration guides | Yes |
| `demo/` | Optional manual webpage, mock backend and launcher | No |
| `tests/core/` | Automated API and interview-engine tests | No |
| `tests/demo/` | Automated manual-page tests | No |
| `tests/support/` | Shared synthetic fixtures and diagnostic helpers | No |
| `model_profiles/` | Optional local interviewer profiles; private credentials stay ignored | No |
| `docs/delivery/` | File manifest, provenance and verification | No |
| `docs/evaluation/` | Saved GLM/Qwen score reports, not evaluation programs | No |

No batch runner, simulated-patient model, case menu or recorded case/transcript
bundle is included. Local credentials, runtime databases and logs are not
shipping files. The production service runs without demo or test directories.

## 1. Install and configure

Use Python 3.11+ and run commands from the project root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp core/.env.example core/.env
```

For a fresh installation only: fill `core/.env` with the model URL/key/name,
backend URL and service authentication tokens. Do not overwrite configured
files during an update. Filled credential files must never be committed.
Process environment variables override file settings.

## 2. Production API — real frontend/backend integration

```bash
python -m uvicorn core.app.main:create_app --factory \
  --host 127.0.0.1 --port 8000 --workers 1
```

This starts the real engine without a demo webpage or mock backend. Keep one
API worker with the current SQLite/in-process-lock design. Use `/health`,
`/docs` and `/openapi.json`. Production authentication remains enabled;
POSTs require `Authorization`, `X-Request-ID` and `Idempotency-Key`. Retry the
same business operation using the same idempotency key and body.

### Backend responsibilities

1. Backend determines visit type and prepares authorized, de-identified context.
   Start using `POST /v1/consultations` with only `consultation_id`. AI fetches
   `GET /ai/consultations/{consultation_id}/context` once and persists the snapshot;
   do not resend the full record every turn.
2. Supply patient ID, valid age, sex, pregnancy status, visit information,
   relevant authorized history and explicit availability. Pregnancy values are
   `not_pregnant`, `pregnant`, `not_applicable`, `prefer_not_to_say`. The current
   engine treats `visit_type=first` as new and other values as returning; agree
   the mapping of `urgent`/`telehealth` before integration. Empty history does not
   prove a new visit or a clinical denial.
3. Send actual current BP, oxygen saturation/pulse, temperature, height and weight
   in optional `initial_measurements`: seven numeric metrics with source IDs,
   units, timestamps and acquisition outcome. Do not substitute historical,
   invented or default-normal readings. Missing readings do not reject creation;
   the pre-intake workflow opens a measurement task.
4. A task can combine repeats and missing first-time readings without a first/next
   sequence. Preserve `mearsument_request_id` (the legacy spelling), `metrics`,
   `reason`, `repeat_of_request_id` and `repeat_measurement_ids`. Only mapped
   metrics use the assigned original `repeat_of_measurement_id`; first-time
   readings use `null`. Post real results to `/measurements` under the same task.
5. Keep `/messages` and `/measurements` available while readings are pending.
   Agreement is not required to unlock entry; chat does not replace actual
   numerical results. Partial results use `not_completed`, a nonblank
   `failure_reason`, and omitted blanks, not zero. A partial submission resolves
   the task; actual repeats are still checked. Explicit refusal records `declined`.
   Only explicit inability consumes the two-barrier-reply limit, not agreement,
   questions or waiting for staff. Pre-intake replies do not consume interview turns.
6. Save and forward complete API inputs, responses, telemetry and notifications.
   Display returned `question`, measurement `reason`, action `message` and preview
   text rather than adding client-only greetings or handoff text. `/status` is
   not a full transcript. New measurements and corrections use their API operations;
   a provider's conversation memory does not replace persisted state.

Supplied readings and patient messages pass front-loaded safety checks. Urgent
alerts take precedence and must not await repeats or summary generation. The AI
never interprets otoscope images or stethoscope recordings; backend stores media
for physician review. Patient-profile-specific rules and the contract are authoritative.

### Patient confirmation and physician handoff

- AI sends patient display text through
  `POST /ai/consultations/{id}/summary-previews`.
- Submit verbatim feedback to `POST /v1/consultations/{id}/summary-confirmations`
  with `message_id`, `summary_id`, `summary_version`, `text`, `occurred_at`.
  AI decides `confirm`, `request_changes` or `clarify`; ambiguity does not silently
  confirm, and an old summary version returns 409.
- After confirmation, AI sends prepared S/O and `physician_summary_text` through
  `POST /ai/consultations/{id}/physician_summary`. Backend deduplicates by
  `event_id` and acknowledges with HTTP 202 and a Receipt. The same package is
  available at `GET /v1/consultations/{id}/physician_summary`.
- L3/L4 alerts are independent; the asynchronous physician handoff summary uses
  `confirmation_status=not_required` and does not await patient confirmation.
- Physician display text has four headings: Patient profile, Subjective,
  Objective, Safety and handoff metadata. Preserve line breaks. Evidence IDs
  stay in structured JSON, not visible physician prose.

The obsolete `summary-replies` route and old structured confirmation request
are unsupported. Patient previews are text-only; physician S/O uses its own
endpoint. See the [documentation index](docs/README.md),
[OpenAPI contract](core/contracts/openapi.json),
[context examples](core/contracts/examples/README.md) and
[runtime telemetry guide](core/docs/observability-and-context.md#backend-runtime-telemetry).

## 3. Optional manual demo

No model credentials needed:

```bash
python -m demo.run --engine demo --host 127.0.0.1 --open
```

With your configured GLM profile:

```bash
python -m demo.run --engine model --interview-profile glm-flashx \
  --host 127.0.0.1 --open
```

For Qwen, replace `glm-flashx` with `qwen-flash`. See
[model profiles](model_profiles/README.md) for fresh setup. Without profile files,
`python -m demo.run --engine model` uses `core/.env`. Model-mode conversations
call paid providers; the fake demo engine does not.

The launcher starts AI on port 8000 and a mock backend on 8001. If occupied,
use `--port 8010 --backend-port 8011`. Open `/testing`, enter answers manually,
and use the optional initial-reading and later measurement forms, summary
review and physician-summary viewer. The URL is unchanged by the directory rename.
Ctrl+C stops both services. `--local-text-rules on|off` retains the existing
local-text-rule switch; numeric checks and model screening remain enabled.

Mock context/received notifications are in memory. AI state is persisted in
ignored `demo/data/test_lab.sqlite3`; use `--database-path /path/to/test.sqlite3`
for an isolated database. Existing databases moved with the directory and were
not cleared. The demo is not the production frontend or real patient backend.

## 4. Automated verification and saved reports

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m tests.core.smoke_test
```

Tests use fake models/backends and do not make paid model calls.
[Saved GLM/Qwen reports](docs/evaluation/README.md) keep their original scores;
these are historical evidence, not real-patient safety validation or guaranteed
performance. [Verification](docs/delivery/DELIVERY_VERIFICATION.md) describes
checks on this tree; [the manifest](docs/delivery/DELIVERY_MANIFEST.json) records
file hashes and source provenance.
