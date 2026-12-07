# Manual integration demo

An optional webpage and mock backend for manually exercising the production API.
No simulated patient, batch runner or case-selection controls are included.
Run from the repository root; the webpage stays at `/testing`.

```bash
python -m demo.run --engine demo --host 127.0.0.1 --open
python -m demo.run --engine model --interview-profile glm-flashx --host 127.0.0.1
python -m demo.run --engine model --interview-profile qwen-flash --host 127.0.0.1
```

Choose one command. Fake `demo` mode needs no model key. Model mode requires
configured credentials and calls paid providers; see
[model profiles](../model_profiles/README.md). Use `--port 8010 --backend-port 8011`
if the default ports are occupied. Ctrl+C stops both services.

| File | Responsibility |
|---|---|
| `run.py` | Launch and stop AI and the local mock backend |
| `app.py` | Attach optional UI routes around the production app |
| `web_routes.py` | Manual-page data and viewer endpoints |
| `web/` | HTML, JavaScript and styles |
| `mock_backend.py` | Synthetic context and notification receiver |
| `demo_engine.py` | Explicit fake commands for smoke tests, not a patient model |
| `selectable_engine.py` | Bind a configured GLM/Qwen interviewer to each consultation |

Automated page tests live in `tests/demo/`, not in this directory. Install
through root `requirements.txt` or `requirements-dev.txt`.

Optional initial readings are registered on the mock backend before intake.
Blank values remain missing. The AI may open one task for both missing and
repeated measurements; chat and reading entry remain available together.
Only repeats carry their assigned original reading IDs. Partial submissions
use `not_completed` and omit blanks, not zero or refusal.

The female-patient setup selector supplies pregnancy status for mock context.
Existing authorized context is not overwritten when mock registration is off.
Patients can correct or confirm summary text; physician S/O uses its separate
notification/API viewer.

State is saved in ignored `demo/data/test_lab.sqlite3`; use `--database-path`
to select another file. Backend context/notification lists are in memory and
reset on restart. Databases are local runtime data, never distribution files.
Existing databases were retained during the directory rename.

Use the authenticated `core.app.main:create_app` factory for production, not
this launcher. See [root integration instructions](../README.md).

## Regenerate both summaries without repeating the interview

Run from the repository root; no HTTP service is required:

```bash
python -m demo.regenerate_summary CONSULTATION_ID \
  --interview-profile glm-flashx
```

Use `qwen-flash` to select Qwen. The command reads `demo/data/test_lab.sqlite3`
(override with `--database PATH`) and calls the normal summary-generation
engine. It uses the original intake conversation and backend context/readings,
excluding old generated summaries and later summary-review replies/corrections.
It does not rerun the conversation. The model call incurs provider charges.

Outputs are newly generated drafts saved under
`demo/summary_replays/CONSULTATION_ID/TIMESTAMP/`: `patient_summary.md`,
`physician_summary.md`, full `summary_replay.json`, actual `summary_inputs.json`,
the prompt and mapping audit. Override the output root with `--output-dir PATH`.
The default operation leaves the database and original dialogue unchanged.
Add `--flat-output --output-dir EXISTING_FOLDER` to put timestamp-prefixed files
directly beside existing summaries. Patient text preserves topic bullets, with
the final confirmation request in its own paragraph, including in API responses.
Only explicitly adding `--update-database` saves a new pending-confirmation
summary revision. `--include-summary-corrections` explicitly includes later
patient feedback. Identical wording from a stochastic model is not guaranteed.
