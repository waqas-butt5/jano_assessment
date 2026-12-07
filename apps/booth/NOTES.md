# Booth implementation notes

## Trade-offs

Next.js App Router serves both the booth screens and the booth API in one Node process, so the AI service token, `api-log.jsonl`, and process lifetime are bundled with the UI server. shadcn/ui and Tailwind use Jano theme tokens from the design system. Physician summary from the stand-in is rendered as plain text with heading lines (`PhysicianText`), not as raw HTML from the API.

On a retryable failure the client resends the **same** message body; the doctor is expected to edit text **before** the first send, not after a retryable error. A non-retryable failure clears the pending call key so they can correct the input and send again.

## Cut

Deliberately out of scope for this delivery: read-aloud, a session list/history UI, zip export, and machine translation. Sensible next steps would be read-aloud via the browser `speechSynthesis` API, then a small local session index (filename + date) under `SESSIONS_DIR`.

## AI tools

Cursor (Superpowers / SDD) produced the implementation plan from `BRIEF.md` and drove tasks 1–15 in this repo. The author reviewed outbound API shapes against `core/contracts/openapi.json` and against the three example session trees bundled for the assessment.

## Unclear service behaviour

- `mearsument_request_id` is spelled that way in the OpenAPI contract (not `measurement`).
- Alert payloads expose human-readable text in `message`; an example alert session stores an empty `reason` field — this app persists `message` for display.
- Notifications from `/status` can lag behind the UI state the booth already applied from message responses.
- `consent.confirmed_at` must not be after `started_at` (enforced in validation).
- Four pytest failures in the AI-team test suite are known and documented upstream; they are not introduced by this booth app.