# Jano booth app

Browser UI for a single consultation at a time: intake, Q&A with the AI assistant, doctor review, and session files on disk.

## Setup

**Requirements:** Python 3.11+, Node 20+.

1. From the repo root, configure the booth (only if `start` has not already created it):

   ```bash
   cp apps/booth/booth.env.example apps/booth/booth.env
   ```

2. Start the booth (macOS/Linux):

   ```bash
   apps/booth/start
   ```

   On Windows use `apps/booth/start.cmd`.

   The script installs npm dependencies if needed, builds the Next.js app, starts the AI service, then serves the booth. Google Chrome should open [http://127.0.0.1:3000](http://127.0.0.1:3000) (port comes from `APP_PORT` in `booth.env`). Close the terminal or stop the process to shut down the booth server and the AI service together.

## `booth.env`

Copy `booth.env.example` to `booth.env` and edit values there. Keys:

| Variable | Purpose |
| --- | --- |
| `BOOTH_AI_MODE` | `demo` = scripted answers, no API key. `model` = real AI (needs a profile file from the AI team). |
| `BOOTH_AI_PROFILE` | Model mode only: filename under `model_profiles/` (e.g. `glm-flashx` → `model_profiles/glm-flashx.env`). Do not commit profile files. |
| `AI_BASE_URL` | Base URL of the AI service (`run_ai.py` listens here; the stand-in backend uses the next port). |
| `AI_SERVICE_TOKEN` | Bearer token for outbound AI calls. Leave blank locally when the service does not require auth from this machine. |
| `APP_PORT` | Port for the booth Next.js server (default `3000`). |
| `SESSIONS_DIR` | Directory for saved consultations. If blank, sessions go under `~/JanoBoothSessions`. |

For **model** mode you only need `BOOTH_AI_MODE=model` plus the profile `.env` file the AI team supplies in `model_profiles/`.

## Architecture

The booth token and session logging stay on the server; the browser talks only to Next.js.

```
┌─────────┐     HTTP      ┌──────────────────────────────┐
│ Chrome  │ ────────────► │ Next.js (App Router)         │
│ (UI)    │ ◄──────────── │  • pages + route handlers    │
└─────────┘               │  • proxy to AI + stand-in    │
                          └───────────┬──────────────────┘
                                      │
                    ┌─────────────────┴─────────────────┐
                    ▼                                   ▼
            /v1  AI service                    /testing  stand-in
            (real or demo)                     (physician API stub)
                    │
                    └──────── writes consultations to SESSIONS_DIR
```

## Session folders

Each consultation is stored under `SESSIONS_DIR` in a folder named:

`<YYYY-MM-DD>_<HHMMSS>_<consultation_id>/`

Typical contents:

- `session.json` — canonical record for the consultation.
- `api-log.jsonl` — one JSON object per outbound API call (no auth secrets).
- `audio/answer-NN.webm` — voice answers tied to message POSTs.
- `audio/summary-reply-NN.webm` — voice replies during patient summary.
- `live.json` — resume state for an in-progress session (not validated by the checker schema).

Validate saved sessions:

```bash
python apps/booth/tools/check_session.py --all <SESSIONS_DIR>
```

Use `python3` if `python` is not on your PATH.

## Browser tests (Playwright)

From `apps/booth/`:

```bash
npm run test:e2e
```

The first run installs Chromium if needed. Tests start the demo AI service and Next.js dev server automatically (isolated sessions under `.e2e-sessions/`). Set `PLAYWRIGHT_REUSE_SERVER=1` to reuse an already-running booth on port 3000.

Requires Python **3.11+** on your PATH (`python3.12` is tried first). Override with `BOOTH_PYTHON=/path/to/python3.12`.

## Limitations

- No list of past sessions in the UI.
- No zip export of a session folder.
- No read-aloud (text-to-speech) for assistant or physician text.
- No automatic translation; speech language **`fil-PH`** (Filipino) is selectable in intake, and the original recognised words are stored in `stt_raw_text` on voice turns.
- Unsent audio is not saved: each answer row must correspond to a successful messages POST.
- A finished session without a doctor rating fails `check_session.py` on purpose.